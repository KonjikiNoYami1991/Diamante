"""Application-wide settings (language, theme, last used profile). No secrets."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from diamante.core import paths
from diamante.core.i18n import AVAILABLE_LANGUAGES, DEFAULT_LANGUAGE
from diamante.core.profiles import THEMES, atomic_write_json

TEXT_SCALE_MIN, TEXT_SCALE_MAX, TEXT_SCALE_STEP = 80, 200, 10


class AppSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    language: str = DEFAULT_LANGUAGE
    theme: str = "dark"
    last_profile_id: str | None = None
    collapsed_groups: list[str] = []  # sidebar groups the user closed (Qt interface)
    text_scale: int = 100  # text size in percent of the system's (Qt interface)

    @field_validator("text_scale")
    @classmethod
    def _text_scale(cls, value: int) -> int:
        return min(max(int(value), TEXT_SCALE_MIN), TEXT_SCALE_MAX)

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        return value if value in AVAILABLE_LANGUAGES else DEFAULT_LANGUAGE

    @field_validator("theme")
    @classmethod
    def _theme(cls, value: str) -> str:
        return value if value in THEMES else "dark"


def load_settings(path: Path | None = None) -> AppSettings:
    path = path or paths.settings_file()
    if not path.exists():
        return AppSettings()
    try:
        return AppSettings.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValidationError):
        return AppSettings()


def save_settings(settings: AppSettings, path: Path | None = None) -> None:
    atomic_write_json(path or paths.settings_file(), settings.model_dump(mode="json"))
