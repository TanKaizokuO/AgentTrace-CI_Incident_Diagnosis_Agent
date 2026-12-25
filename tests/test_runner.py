import json

import pytest

from agenttrace.__main__ import main
from agenttrace.runner import Options


def test_replay_from_the_command_line_finds_the_saved_replies(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["uv-run-50709429606", "--replay"]) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "complete"
    assert report["diagnosis"]["evidence"]


@pytest.mark.parametrize("other", ["record", "replay"])
def test_live_text_is_neither_recorded_nor_replayed(other: str) -> None:
    with pytest.raises(ValueError, match="live"):
        Options(live=True, **{other: True})
