"""Minimal i18n: JSON catalogs in ``diamante/locales``, Italian by default."""

from __future__ import annotations

import json
from functools import cache
from importlib import resources
from typing import Any

DEFAULT_LANGUAGE = "it"
FALLBACK_LANGUAGE = "en"
AVAILABLE_LANGUAGES = ("it", "en")


@cache
def load_catalog(language: str) -> dict[str, str]:
    if language not in AVAILABLE_LANGUAGES:
        raise ValueError(f"Unsupported language: {language}")
    text = resources.files("diamante.locales").joinpath(f"{language}.json").read_text("utf-8")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid catalog for {language}")
    return data


class Translator:
    def __init__(self, language: str = DEFAULT_LANGUAGE) -> None:
        self.language = language if language in AVAILABLE_LANGUAGES else DEFAULT_LANGUAGE

    def set_language(self, language: str) -> None:
        if language not in AVAILABLE_LANGUAGES:
            raise ValueError(f"Unsupported language: {language}")
        self.language = language

    def t(self, key: str, **kwargs: Any) -> str:
        text = load_catalog(self.language).get(key) or load_catalog(FALLBACK_LANGUAGE).get(key)
        if text is None:
            return key
        try:
            return text.format(**kwargs) if kwargs else text
        except (KeyError, IndexError, ValueError):
            return text


_default = Translator()


def set_language(language: str) -> None:
    _default.set_language(language)


def t(key: str, **kwargs: Any) -> str:
    return _default.t(key, **kwargs)
