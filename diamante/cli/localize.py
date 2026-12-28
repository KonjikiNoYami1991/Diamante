"""The command line in the chosen language: help, headings and usage errors.

Commands are declared in English, with their help next to them; the translations are in
``locales/source.<language>.json``, by English text. ``typer`` has no Italian texts of its
own, so its headings and the usual usage errors are translated here too.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable, Iterator
from gettext import gettext
from typing import Any

import typer
from typer import rich_utils
from typer._click.formatting import HelpFormatter
from typer.main import get_command

from diamante.core.i18n import tr

# Usage errors of typer, built in English with the names inside. Of the named groups,
# ``kind`` is a word to translate and ``why`` another message; ``name`` stays as it is.
USAGE_ERRORS = (
    (r"(?P<why>.+) Did you mean (?P<name>.+)\?", "{why} Did you mean {name}?"),
    (r"(?P<why>.+) \(Possible options: (?P<name>.+)\)", "{why} (Possible options: {name})"),
    (r"Missing (?P<kind>option|argument) (?P<name>.+?)\.", "Missing {kind} {name}."),
    (r"No such option: (?P<name>.+)", "No such option: {name}"),
    (r"No such command (?P<name>.+)\.", "No such command {name}."),
    (r"Option (?P<name>.+) requires an argument\.", "Option {name} needs a value."),
    (r"Option (?P<name>.+) does not take a value\.", "Option {name} does not take a value."),
    (r"Got unexpected extra argument\(?s?\)? \((?P<name>.+)\)", "Unexpected arguments: {name}"),
    (r"Invalid value for (?P<name>.+?): (?P<why>.+)", "Invalid value for {name}: {why}"),
    (r"Value (?P<name>.+) is not a valid (?P<kind>\w+)\.", "Value {name} is not a valid {kind}."),
    (r"Input should be a valid (?P<kind>number|integer)\b.*", "{kind} is needed."),
    (r"Input should be greater than or equal to (?P<name>.+)", "it must be {name} or more."),
    (r"Input should be less than or equal to (?P<name>.+)", "it must be {name} or less."),
)

# Words of typer translated by name: the catalogue test looks for them here.
TYPER_WORDS = (
    "option",
    "argument",
    "integer",
    "number",
    "float",
    "boolean",
    "Usage: ",
    "Options",
    "Arguments",
    "Commands",
    "Error",
    "Aborted.",
    "Aborted!",
    "Missing command.",
    "Show this message and exit.",
    "(deprecated) ",
    "(dynamic)",
    "[default: {}]",
    "[required]",
    "default: {default}",
    "required",
    "Try [blue]'{command_path} {help_option}'[/] for help.",
)


def help_key(text: str) -> str:
    """A help text as the catalogue names it: line breaks inside a paragraph dropped."""
    return "\n\n".join(" ".join(part.split()) for part in text.split("\n\n"))


def help_texts(command: Any) -> Iterator[tuple[Any, str]]:
    """Every (object, text) with a help text in ``command`` and its sub-commands."""
    if command.help:
        yield command, command.help
    # The --help option is made on request, then kept by the command.
    help_option = command.get_help_option(typer.Context(command))
    for param in dict.fromkeys((*command.params, *([help_option] if help_option else []))):
        if getattr(param, "help", None):
            yield param, param.help
    for child in getattr(command, "commands", {}).values():
        yield from help_texts(child)


def usage_error(message: str) -> str:
    for pattern, text in USAGE_ERRORS:
        match = re.fullmatch(pattern, message.strip(), re.DOTALL)
        if match is not None:
            parts = match.groupdict()
            if "why" in parts:
                parts["why"] = usage_error(parts["why"])
            if "kind" in parts:
                parts["kind"] = tr(parts["kind"])
            return tr(text, **parts)
    return tr(message)


def _translate_typer() -> None:
    """Headings and errors of typer. Only once per process, before the command runs."""
    for name, module in list(sys.modules.items()):
        if name.partition(".")[0] == "typer" and getattr(module, "_", None) is gettext:
            module._ = tr  # type: ignore[attr-defined]
    for name in (
        "DEPRECATED_STRING",
        "DEFAULT_STRING",
        "REQUIRED_LONG_STRING",
        "ARGUMENTS_PANEL_TITLE",
        "OPTIONS_PANEL_TITLE",
        "COMMANDS_PANEL_TITLE",
        "ERRORS_PANEL_TITLE",
        "ABORTED_TEXT",
        "RICH_HELP",
    ):
        setattr(rich_utils, name, tr(getattr(rich_utils, name)))
    write_usage = HelpFormatter.write_usage

    def write_usage_translated(self: Any, prog: str, args: str = "", prefix: Any = None) -> None:
        write_usage(self, prog, args, tr("Usage: ") if prefix is None else prefix)

    HelpFormatter.write_usage = write_usage_translated  # type: ignore[method-assign]
    show = rich_utils.rich_format_error

    def show_translated(error: Any) -> None:
        message = usage_error(error.format_message())
        error.format_message = lambda: message
        show(error)

    rich_utils.rich_format_error = show_translated


def localized(app: typer.Typer) -> Callable[[], Any]:
    """``app`` ready to run, in the language set with ``set_language``."""
    if tr("Options") == "Options":  # English: nothing to translate
        return app
    command = get_command(app)
    for owner, text in help_texts(command):
        owner.help = tr(help_key(text))
    _translate_typer()
    return command
