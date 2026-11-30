"""Frontend of spinach: source text to AST nodes.

Uses the Rust parser (spinach_parser) when installed, and falls back to the
pure-Python Lark parser otherwise. Both paths produce the same AST nodes.
"""

import json
from functools import lru_cache
from pathlib import Path

from lark import Lark
from lark.exceptions import VisitError

from .ast_builder import AstBuilder
from .errors import SpinachError
from .json_ast import build as build_from_json

try:
    from spinach_parser import parse as _rust_parse
except ImportError:
    _rust_parse = None


@lru_cache(maxsize=1)
def _build_parser() -> Lark:
    grammar_path = Path(__file__).resolve().parent / "grammar.lark"
    try:
        grammar = grammar_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise FileNotFoundError(
            f"Spinach grammar file not found: {grammar_path}"
        ) from None
    except PermissionError:
        raise PermissionError(
            f"Permission denied reading grammar file: {grammar_path}"
        ) from None
    return Lark(grammar, start="start", parser="lalr")


class Parser:  # pylint: disable=too-few-public-methods
    """Lark-based frontend, kept for syntax-error positions (LSP) and as fallback."""

    @staticmethod
    def get_tree(code: str):
        """Parse *code* and return the Lark parse tree."""
        return _build_parser().parse(code)


def parse_statements(code: str) -> list:
    """Parse *code* into a list of AST nodes.

    Prefers the Rust parser (fast path); falls back to Lark. All user-facing
    parse errors are raised as SpinachError.
    """
    if _rust_parse is not None:
        try:
            payload = _rust_parse(code)
        except ValueError as exc:
            raise SpinachError(str(exc)) from exc
        return build_from_json(json.loads(payload))
    try:
        return AstBuilder().transform(Parser.get_tree(code))
    except VisitError as exc:
        raise SpinachError(str(exc.orig_exc or exc)) from exc
