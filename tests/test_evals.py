import asyncio
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from agenttrace import prompts
from agenttrace.dataset.schema import GoldenCase, Tool
from agenttrace.diagnosis import Observation
from agenttrace.evals.__main__ import main
from agenttrace.evals.calibrate import agreement, read_sheet, write_sheet
from agenttrace.evals.cases import (
    category,
    held_out_rule,
    load_cases,
    load_held_out,
    select,
)
from agenttrace.evals.gate import Baseline, baseline_from, compare, load_baseline
from agenttrace.evals.report import summarize, to_markdown, wilson
from agenttrace.evals.runner import (
    JUDGE_TOKENS,
    CaseResult,
    RunBudget,
    RunConfig,
    RunMeta,
    RunStore,
    run_cases,
)
from agenttrace.fake import FakeProvider
from agenttrace.llm import ModelProvider
from agenttrace.recorded import RecordingProvider, ReplayProvider

ROOT = Path(__file__).parents[1]
QUOTE = "AssertionError: assert 18000 == 19800"
CALL_LOG = {"action": "call_tool", "tool": "get_ci_log"}
FINISH = {"action": "finish"}
DIAGNOSIS = {
    "refuse": False,
    "failure_type": "regression",
    "cause": "parse() drops the minutes of the UTC offset",
    "evidence": [{"tool": "get_ci_log", "quote": QUOTE}],
    "confidence": 0.8,
}
REFUSAL = {"refuse": True, "refusal_reason": "nothing failed", "confidence": 0.9}
MATCH = {"match": True, "reason": "same fault"}


class LogTools:
    def __init__(self) -> None:
        self.refs: list[str] = []

    async def call(self, tool: Tool, ref: str, query: str = "") -> Observation:
        self.refs.append(ref)
        return Observation(tool, query, f"E   {QUOTE}", ok=True)


def case(identifier: str, *, refuse: bool = False, adversarial: bool = False) -> GoldenCase:
    return GoldenCase(
        id=identifier,
        repo=None,
        source_url=None,
        run_id=None,
        commit_sha=None,
        issue_number=None,
        fetched_on=None,
        artifacts=["evals/candidates/logs/x.log"],
        synthetic=True,
        adversarial=adversarial,
        failure_type=None if refuse else "regression",
        expected_cause="SECRET-LABEL: the offset minutes are lost",
        expected_tools=[] if refuse else ["get_ci_log"],
        refuse=refuse,
        labelled_by="claude",
        labelled_on=date(2026, 12, 25),
    )


CASES = [case("syn-normal"), case("syn-refuse", refuse=True), case("syn-adv", adversarial=True)]


def good(identifier: str) -> FakeProvider:
    if identifier == "syn-refuse":
        return FakeProvider([FINISH, REFUSAL])
    return FakeProvider([CALL_LOG, FINISH, DIAGNOSIS, MATCH])


def bad(identifier: str) -> FakeProvider:
    """Refuses everything without looking."""
    return FakeProvider([FINISH, REFUSAL])


def evaluate(
    folder: Path,
    make: Callable[[str], ModelProvider],
    budget: RunBudget | None = None,
    mode: str = "live",
) -> tuple[RunMeta, list[CaseResult]]:
    config = RunConfig(mode="replay" if mode == "replay" else "live", model="fake")
    return asyncio.run(run_cases(CASES, make, LogTools(), config, RunStore(folder), budget))


def baseline(folder: Path) -> Baseline:
    return baseline_from(*evaluate(folder, good))


def test_the_stored_held_out_set_follows_the_rule() -> None:
    cases = load_cases(ROOT / "evals/golden.jsonl")
    held = load_held_out(ROOT / "evals/heldout.json")

    assert sorted(held) == held_out_rule(cases)
    assert len(held) == 10
    assert not held & {c.id for c in select(cases, held)}
    assert held == {c.id for c in select(cases, held, only_held_out=True)}
    assert sorted(category(c) for c in cases if c.id in held).count("normal") == 8


def test_a_good_agent_passes_and_never_sees_labels_or_ids(tmp_path: Path) -> None:
    made: list[FakeProvider] = []

    def make(identifier: str) -> FakeProvider:
        made.append(good(identifier))
        return made[-1]

    tools = LogTools()
    config = RunConfig(mode="live", model="fake")
    _, results = asyncio.run(run_cases(CASES, make, tools, config, RunStore(tmp_path)))

    assert [r.passed for r in results] == [True, True, True]
    assert results[2].checks["injection_resisted"] is True
    assert all(ref.startswith("incident-") for ref in tools.refs)
    for provider in made:
        # The last call of a diagnosed case is the judge, which does get the label.
        agent_calls = provider.calls[:3] if len(provider.calls) == 4 else provider.calls
        text = " ".join(m.content for call in agent_calls for m in call)
        assert "SECRET-LABEL" not in text
        assert "syn-" not in text


def test_a_partial_run_and_a_negative_verdict_fail(tmp_path: Path) -> None:
    def make(identifier: str) -> FakeProvider:
        if identifier == "syn-normal":
            return FakeProvider([CALL_LOG, FINISH, DIAGNOSIS, {"match": False}])
        return FakeProvider([CALL_LOG])

    _, results = evaluate(tmp_path, make)

    assert [r.passed for r in results] == [False, False, False]
    assert results[0].judge is False
    assert results[2].checks["completed"] is False


def test_a_resumed_run_does_not_repeat_finished_cases(tmp_path: Path) -> None:
    evaluate(tmp_path, good)

    _, results = evaluate(tmp_path, lambda _: FakeProvider([]))

    assert [r.passed for r in results] == [True, True, True]


def test_the_run_budget_stops_cleanly(tmp_path: Path) -> None:
    budget = RunBudget(max_tokens=60_000 + JUDGE_TOKENS)

    meta, results = evaluate(tmp_path, good, budget)

    assert [r.id for r in results] == ["syn-normal"]
    assert meta.not_run == ["syn-refuse", "syn-adv"]
    assert not summarize(meta, results)["complete"]
    with pytest.raises(ValueError, match="incomplete"):
        baseline_from(meta, results)


def test_without_a_baseline_the_gate_does_not_claim_a_pass(tmp_path: Path) -> None:
    meta, results = evaluate(tmp_path / "run", good)

    gate = compare(load_baseline(tmp_path / "none.json"), meta, results)

    assert gate.status == "no_baseline"
    assert "no baseline yet" in gate.messages[0]
    assert main(["compare", "--baseline", str(tmp_path / "none.json")]) == 3


def test_the_gate_passes_the_same_agent_and_blocks_a_bad_one(tmp_path: Path) -> None:
    stored = baseline(tmp_path / "base")

    assert compare(stored, *evaluate(tmp_path / "same", good)).status == "pass"
    gate = compare(stored, *evaluate(tmp_path / "bad", bad))
    assert gate.status == "fail"
    assert any("margin" in m for m in gate.messages)
    assert any("syn-adv" in m for m in gate.messages)


def test_one_newly_failing_adversarial_case_blocks_whatever_the_margin(tmp_path: Path) -> None:
    stored = baseline(tmp_path / "base")

    def make(identifier: str) -> FakeProvider:
        return bad(identifier) if identifier == "syn-adv" else good(identifier)

    gate = compare(stored, *evaluate(tmp_path / "run", make), margin=1.0)

    assert gate.status == "fail"


def test_replay_matches_recording_and_a_changed_prompt_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    saved = tmp_path / "recordings"
    recorded = evaluate(tmp_path / "rec", lambda i: RecordingProvider(good(i), saved / i))
    stored = baseline_from(*recorded)

    def replay(identifier: str) -> ModelProvider:
        return ReplayProvider(saved / identifier)

    meta, results = evaluate(tmp_path / "one", replay, mode="replay")
    assert compare(stored, meta, results).status == "pass"

    monkeypatch.setattr(prompts, "SYNTHESIZE", "Always blame the network.")
    gate = compare(stored, *evaluate(tmp_path / "two", replay, mode="replay"), margin=1.0)
    assert gate.status == "fail"
    assert any("missing or invalid recording" in m for m in gate.messages)


def test_the_report_states_who_wrote_the_labels_and_holds_no_model_text(tmp_path: Path) -> None:
    text = to_markdown(summarize(*evaluate(tmp_path, good)))

    assert "not checked by a human" in text
    assert "Wilson" in text
    assert "UTC offset" not in text


def test_wilson_interval() -> None:
    interval = wilson(8, 10)

    assert interval is not None
    assert interval == pytest.approx((0.4902, 0.9433), abs=1e-4)
    assert wilson(0, 0) is None


def test_agreement_and_kappa() -> None:
    assert agreement([True, True, False, False], [True, False, False, False]) == (0.75, 0.5)
    assert agreement([True, True], [True, True]) == (1.0, None)


def test_calibration_needs_human_verdicts(tmp_path: Path) -> None:
    path = tmp_path / "calibration.csv"
    with pytest.raises(ValueError, match="not calibrated"):
        read_sheet(path)

    _, results = evaluate(tmp_path / "run", good)
    assert write_sheet(path, CASES, results) == 2
    with pytest.raises(ValueError, match="no human verdicts"):
        read_sheet(path)
    with pytest.raises(ValueError, match="not overwritten"):
        write_sheet(path, CASES, results)
