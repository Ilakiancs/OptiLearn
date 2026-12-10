""".env.example matches the code's defaults (issue #63).

setup.sh and the desktop app copy .env.example into .env, so a value that
drifts from app/core/config.py silently overrides the real default. It did:
EMBED_MODEL pointed at an old local path that scripts/download_models.py
cannot download, and the placeholder API keys counted as real keys.
"""

import re
from pathlib import Path

from app.core.config import Settings

ENV_EXAMPLE = Path(__file__).resolve().parents[1] / ".env.example"


def _example_values() -> dict[str, str]:
    values = {}
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Z0-9_]+)=(.*)$", line.strip())
        if match:
            values[match.group(1)] = match.group(2)
    return values


def test_every_setting_in_env_example_exists_in_config():
    defaults = Settings(_env_file=None).model_dump()
    unknown = sorted(set(_example_values()) - set(defaults))
    assert unknown == []


def test_env_example_values_match_config_defaults():
    defaults = Settings(_env_file=None).model_dump()
    differs = {
        key: (value, defaults[key])
        for key, value in _example_values().items()
        if key in defaults and str(defaults[key]).lower() != value.lower()
    }
    assert differs == {}


def test_api_keys_are_blank_so_the_app_stays_local():
    values = _example_values()
    for key in ("GEMMA_API_KEY", "GEMMA_26B_API_KEY", "BEY_API_KEY"):
        assert values.get(key) == "", key
