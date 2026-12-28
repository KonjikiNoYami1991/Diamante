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


@cache
def load_source_catalog(language: str) -> dict[str, str]:
    """English text -> translation (``locales/source.<language>.json``)."""
    name = f"source.{language}.json"
    return json.loads(resources.files("diamante.locales").joinpath(name).read_text("utf-8"))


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

    def tr(self, text: str, **kwargs: Any) -> str:
        """A text written in English in the code: same words, translated by the text itself.

        For messages raised or printed where they happen (errors, check summaries, command
        help); labels of the interface use ``t`` and a key.
        """
        if self.language != FALLBACK_LANGUAGE:
            text = load_source_catalog(self.language).get(text, text)
        return text.format(**kwargs) if kwargs else text


_default = Translator()


def set_language(language: str) -> None:
    _default.set_language(language)


def t(key: str, **kwargs: Any) -> str:
    return _default.t(key, **kwargs)


def tr(text: str, **kwargs: Any) -> str:
    return _default.tr(text, **kwargs)
