"""Frontend of spinach: source text to AST nodes via the Rust parser."""

import json

from spinach_parser import parse as _rust_parse  # pylint: disable=no-name-in-module
from spinach_parser import try_parse as _rust_try_parse  # pylint: disable=no-name-in-module

from .errors import SpinachError
from .json_ast import build as build_from_json


def parse_statements(code: str) -> list:
    """Parse *code* into a list of AST nodes. Parse errors raise SpinachError."""
    try:
        payload = _rust_parse(code)
    except ValueError as exc:
        raise SpinachError(str(exc)) from exc
    return build_from_json(json.loads(payload))


def check_syntax(code: str):
    """Return None if *code* parses, else (line, col, message) with 0-based line/col."""
    result = json.loads(_rust_try_parse(code))
    if result["ok"]:
        return None
    return (max(0, result["line"] - 1), max(0, result["col"] - 1), result["message"])
