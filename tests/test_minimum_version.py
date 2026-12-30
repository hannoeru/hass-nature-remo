"""Keep every declaration of the minimum Home Assistant version identical."""

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_minimum_home_assistant_versions_match() -> None:
    minimum = json.loads((ROOT / "hacs.json").read_text())["homeassistant"]
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())

    assert f"homeassistant>={minimum}" in project["project"]["dependencies"]
    assert project["dependency-groups"]["ha-minimum"] == [
        f"pytest-homeassistant[bluetooth]=={minimum}"
    ]
    assert f"Home Assistant Core {minimum}**" in (ROOT / "README.md").read_text()
