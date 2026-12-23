"""Guards the rules for the local stack: loopback ports, pinned images, healthchecks."""

import re
from pathlib import Path
from typing import Any

import yaml

COMPOSE = yaml.safe_load((Path(__file__).parents[1] / "compose.yaml").read_text())
SERVICES: dict[str, dict[str, Any]] = COMPOSE["services"]


def test_every_published_port_is_loopback_only_and_overridable() -> None:
    ports = [port for service in SERVICES.values() for port in service.get("ports", [])]

    assert ports
    for port in ports:
        assert re.fullmatch(r"127\.0\.0\.1:\$\{AGENTTRACE_\w+_PORT:-\d+\}:\d+", port), port


def test_every_image_is_pinned() -> None:
    for name, service in SERVICES.items():
        image = service["image"]
        assert "@sha256:" in image or re.search(r":\d+\.\d+[\w.-]*$", image), name


def test_every_service_has_a_healthcheck() -> None:
    assert [name for name, service in SERVICES.items() if "healthcheck" not in service] == []
