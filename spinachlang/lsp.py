"""SpinachLang Language Server Protocol (LSP) server.

Features for .sph files over the Language Server Protocol:
  - real-time diagnostics (syntax errors with exact positions from the Rust
    parser, semantic errors positioned at the offending name)
  - go-to-definition, references and rename for declared names and imports
  - document symbols (outline of qubits / bits / lists / pipelines / imports)
  - context-aware completion: gates, keywords, declared names, importable
    modules after `import` / `from`, exported names after `from m import`
  - hover: gate reference docs, and declaration info for user names

All positions produced by the Rust parser are byte offsets; they are converted
to LSP line/character positions here.

Protocol layer: pygls 2.x with lsprotocol
Transport    : stdio (default) or TCP (--tcp, see lsp_main.py)
"""

from __future__ import annotations

import logging
import re
import string
from bisect import bisect_right
from importlib.metadata import PackageNotFoundError, version as _pkg_version
from pathlib import Path
from typing import NamedTuple, Optional
from urllib.parse import unquote, urlparse

from lsprotocol import types
from pygls.lsp.server import LanguageServer

from .errors import SpinachError
from .importer import resolve_module, search_roots
from .parser import check_syntax, parse_statements
from .spinach import Spinach
from .spinach_types import (
    BitDeclaration,
    Export,
    FromImport,
    Import,
    InstructionDeclaration,
    ListDeclaration,
    QubitDeclaration,
)

# ---------------------------------------------------------------------------
# Server identity
# ---------------------------------------------------------------------------
SERVER_NAME = "spinachlang-lsp"
try:
    SERVER_VERSION = _pkg_version("spinachlang")
except PackageNotFoundError:
    SERVER_VERSION = "0.6.0"

logger = logging.getLogger(SERVER_NAME)

# ---------------------------------------------------------------------------
# Quantum gate catalogue
# Each entry: gate_name -> (short_signature, markdown_description)
# ---------------------------------------------------------------------------
_GATES: dict[str, tuple[str, str]] = {
    "H":       ("H qubit",          "**Hadamard** — creates superposition: |0⟩ → |+⟩, |1⟩ → |−⟩"),
    "X":       ("X qubit",          "**Pauli-X** (NOT) — bit-flip: |0⟩ ↔ |1⟩"),
    "N":       ("N qubit",          "**Pauli-X** alias for X"),
    "Y":       ("Y qubit",          "**Pauli-Y** — combined bit and phase flip"),
    "Z":       ("Z qubit",          "**Pauli-Z** — phase flip: |1⟩ → −|1⟩"),
    "S":       ("S qubit",          "**S gate** — phase rotation by π/2 around Z"),
    "ST":      ("ST qubit",         "**S† gate** — adjoint of S, rotation by −π/2"),
    "T":       ("T qubit",          "**T gate** — phase rotation by π/4 around Z"),
    "TT":      ("TT qubit",         "**T† gate** — adjoint of T, rotation by −π/4"),
    "SX":      ("SX qubit",         "**√X gate** — square root of X"),
    "SXDG":    ("SXDG qubit",       "**√X† gate** — adjoint of √X"),
    "V":       ("V qubit",          "**V gate** — √X up to a global phase (SX is exact √X)"),
    "VDG":     ("VDG qubit",        "**V† gate** — adjoint of V"),
    "RX":      ("RX(θ) qubit",      "**RX(θ)** — rotation around X by θ half-turns (θπ radians)"),
    "RY":      ("RY(θ) qubit",      "**RY(θ)** — rotation around Y by θ half-turns"),
    "RZ":      ("RZ(θ) qubit",      "**RZ(θ)** — rotation around Z by θ half-turns"),
    "U1":      ("U1(λ) qubit",      "**U1(λ)** — IBM diagonal gate, λ in half-turns"),
    "U2":      ("U2(φ,λ) qubit",    "**U2(φ,λ)** — IBM 2-angle gate, half-turns"),
    "U3":      ("U3(θ,φ,λ) qubit",  "**U3(θ,φ,λ)** — full SU(2), half-turns"),
    "TK1":     ("TK1(α,β,γ) qubit","**TK1(α,β,γ)** — TKET Euler decomposition, half-turns"),
    "PX":      ("PX(e,p) qubit",    "**PhasedX(e,p)** — X rotation around a phase-shifted axis"),
    "PHASEDX": ("PHASEDX(e,p) qubit","**PhasedX(e,p)** — alias for PX"),
    "R":       ("RESET qubit",      "**Reset** — resets the qubit to |0⟩"),
    "RESET":   ("RESET qubit",      "**Reset** — alias for R"),
    "CX":      ("CX(ctrl) target",  "**CNOT** — flips target when control is |1⟩"),
    "CNOT":    ("CNOT(ctrl) target","**CNOT** — alias for CX"),
    "FCX":     ("FCX(target) ctrl","**FCX** — CNOT with control and target swapped"),
    "FCNOT":   ("FCNOT(target) ctrl","**FCNOT** — alias for FCX"),
    "CY":      ("CY(ctrl) target",  "**Controlled-Y** — applies Y when control is |1⟩"),
    "FCY":     ("FCY(target) ctrl", "**FCY** — CY with control and target swapped"),
    "CZ":      ("CZ(ctrl) target",  "**Controlled-Z** — phase flip when both qubits are |1⟩"),
    "FCZ":     ("FCZ(target) ctrl", "**FCZ** — CZ with control and target swapped"),
    "CH":      ("CH(ctrl) target",  "**Controlled-H** — applies H when control is |1⟩"),
    "FCH":     ("FCH(target) ctrl", "**FCH** — CH with control and target swapped"),
    "CU1":     ("CU1(a,ctrl) target","**CU1(a,ctrl)** — controlled-U1, a in half-turns"),
    "CRX":     ("CRX(a,ctrl) target","**CRX(a,ctrl)** — controlled-Rx, a in half-turns"),
    "CRY":     ("CRY(a,ctrl) target","**CRY(a,ctrl)** — controlled-Ry, a in half-turns"),
    "CRZ":     ("CRZ(a,ctrl) target","**CRZ(a,ctrl)** — controlled-Rz, a in half-turns"),
    "SWAP":    ("SWAP(other) target","**SWAP** — exchanges the states of two qubits"),
    "ECR":     ("ECR(ctrl) target", "**ECR** — echoed cross-resonance (self-adjoint)"),
    "ISWAP":   ("ISWAP(a,other) target","**ISWAP(a,other)** — parameterised iSWAP, a in half-turns"),
    "ISWAPMAX":("ISWAPMAX(other) target","**ISWAPMax** — maximal iSWAP (≡ ISWAP(1))"),
    "ZZMAX":   ("ZZMAX(other) target","**ZZMax** — maximum ZZ interaction (≡ ZZPhase(1))"),
    "ZZPH":    ("ZZPH(a,other) target","**ZZPhase(a,other)** — ZZ interaction, a in half-turns"),
    "XXPH":    ("XXPH(a,other) target","**XXPhase(a,other)** — XX interaction, a in half-turns"),
    "YYPH":    ("YYPH(a,other) target","**YYPhase(a,other)** — YY interaction, a in half-turns"),
    "FSIM":    ("FSIM(θ,φ,other) target","**FSim(θ,φ,other)** — fermionic simulation, half-turns"),
    "TK2":     ("TK2(a,b,c,other) target","**TK2(a,b,c,other)** — TKET canonical 2-qubit gate"),
    "PHISWAP": ("PHISWAP(p,t,other) target","**PhasedISWAP(p,t,other)** — phased iSWAP"),
    "CCX":     ("CCX(c1,c2) target","**Toffoli** — flips target when both controls are |1⟩"),
    "TOFFOLI": ("TOFFOLI(c1,c2) target","**Toffoli** — alias for CCX"),
    "CSWAP":   ("CSWAP(ctrl,other) target","**Fredkin** — swaps target↔other when ctrl is |1⟩"),
    "FREDKIN": ("FREDKIN(ctrl,other) target","**Fredkin** — alias for CSWAP"),
    "XXP3":    ("XXP3(a,q1,q2) target","**XXPhase3(a,q1,q2)** — simultaneous XX on all pairs"),
    "M":       ("M [bit] target",   "**Measure** — collapses the qubit into a classical bit"),
    "MEASURE": ("MEASURE [bit] target","**Measure** — alias for M"),
    "MX":      ("MX [bit] target",  "**Measure in X basis** — H then M"),
    "MY":      ("MY [bit] target",  "**Measure in Y basis** — S†, H then M"),
    "MZ":      ("MZ [bit] target",  "**Measure in Z basis** — alias for M"),
    "PREP":    ("PREP([amps]) [qubits]","**State prep** — PREP([a0..a2^n-1]) prepares amplitudes (auto-normalized)"),
    "BARRIER": ("BARRIER ...",      "**Barrier** — prevents reordering across this point"),
    "PHASE":   ("PHASE(a) target",  "**Global phase** — adds e^{i·a·π} to the circuit scalar"),
    "CIRCBOX": ("CIRCBOX(name) [targets]","**CircBox** — embeds a named pipeline as a sub-circuit"),
    "NOT":     ("NOT [src] bit",    "**Classical NOT** — bit = NOT src (in-place if no src)"),
    "SET":     ("SET(0|1) bit",     "**Classical SET** — bit = 0 or 1"),
    "AND":     ("AND(b0,b1) bit",   "**Classical AND** — bit = b0 AND b1"),
    "OR":      ("OR(b0,b1) bit",    "**Classical OR** — bit = b0 OR b1"),
    "XOR":     ("XOR(b0,b1) bit",   "**Classical XOR** — bit = b0 XOR b1"),
    "COPY":    ("COPY(src) bit",    "**Classical COPY** — bit = src"),
}

_GATE_NAMES: list[str] = sorted(_GATES)

_KEYWORDS = ["import", "from", "as", "export", "if", "else", "and", "or", "not", "q", "b"]

_SYMBOL_KINDS = {
    "qubit": types.SymbolKind.Variable,
    "bit": types.SymbolKind.Variable,
    "list": types.SymbolKind.Array,
    "pipeline": types.SymbolKind.Function,
    "imported": types.SymbolKind.Function,
    "module": types.SymbolKind.Module,
}

_COMPLETION_KINDS = {
    "qubit": types.CompletionItemKind.Variable,
    "bit": types.CompletionItemKind.Variable,
    "list": types.CompletionItemKind.Variable,
    "pipeline": types.CompletionItemKind.Function,
    "imported": types.CompletionItemKind.Function,
    "module": types.CompletionItemKind.Module,
}

_WORD_CHARS = frozenset(string.ascii_letters + string.digits + "_.")
_WORD_RE = r"(?<![A-Za-z0-9_.]){}(?![A-Za-z0-9_.])"

# ---------------------------------------------------------------------------
# Server instance
# ---------------------------------------------------------------------------
server = LanguageServer(
    name=SERVER_NAME,
    version=SERVER_VERSION,
    text_document_sync_kind=types.TextDocumentSyncKind.Full,
)


# ---------------------------------------------------------------------------
# Symbol model + source position helpers (byte offsets come from the Rust parser)
# ---------------------------------------------------------------------------

class Symbol(NamedTuple):
    """A named binding declared in a .sph file, with its byte-offset span."""

    name: str
    kind: str  # qubit | bit | list | pipeline | module | imported
    span: Optional[tuple[int, int]]
    detail: str
    module: Optional[str] = None  # for imports: the module this binding comes from
    import_name: Optional[str] = None  # for from-imports: the original name in the module


def _span_tuple(span) -> Optional[tuple[int, int]]:
    return (span[0], span[1]) if span else None


def symbols_of(source: str) -> list[Symbol]:
    """Parse *source* with the Rust parser and return its declared symbols."""
    try:
        statements = parse_statements(source)
    except SpinachError:
        return []
    symbols = []
    for stmt in statements:
        if isinstance(stmt, QubitDeclaration):
            symbols.append(Symbol(stmt.name, "qubit", _span_tuple(stmt.span), f"qubit {stmt.qubit}"))
        elif isinstance(stmt, BitDeclaration):
            symbols.append(Symbol(stmt.name, "bit", _span_tuple(stmt.span), f"bit {stmt.bit}"))
        elif isinstance(stmt, ListDeclaration):
            items = ", ".join(str(i) for i in stmt.items)
            symbols.append(Symbol(stmt.name, "list", _span_tuple(stmt.span), f"[{items}]"))
        elif isinstance(stmt, InstructionDeclaration):
            params = ", ".join(stmt.pipeline.params)
            sig = f"{stmt.name}({params})" if params else stmt.name
            symbols.append(Symbol(stmt.name, "pipeline", _span_tuple(stmt.span), sig))
        elif isinstance(stmt, Import):
            local = stmt.alias or stmt.module.split(".")[-1]
            detail = f"import {stmt.module}" + (f" as {stmt.alias}" if stmt.alias else "")
            symbols.append(Symbol(local, "module", _span_tuple(stmt.span), detail, module=stmt.module))
        elif isinstance(stmt, FromImport):
            for name, alias in stmt.items:
                local = alias or name
                symbols.append(
                    Symbol(local, "imported", _span_tuple(stmt.span),
                           f"from {stmt.module} import {name}", module=stmt.module, import_name=name)
                )
    return symbols


def line_starts(source: str) -> list[int]:
    """Byte offset of the start of each line."""
    starts = [0]
    for i, ch in enumerate(source):
        if ch == "\n":
            starts.append(i + 1)
    return starts


def offset_to_pos(starts: list[int], offset: int) -> tuple[int, int]:
    """Convert a byte offset to a 0-based (line, character) LSP position."""
    line = bisect_right(starts, offset) - 1
    return (line, offset - starts[line])


def pos_to_offset(starts: list[int], line: int, character: int, source_len: int) -> int:
    """Convert a 0-based (line, character) position to a byte offset (clamped)."""
    line = min(max(line, 0), len(starts) - 1)
    return min(starts[line] + max(character, 0), source_len)


def word_at(source: str, line: int, character: int) -> tuple[str, int, int]:
    """Return (word, start_offset, end_offset) for the identifier/dotted name
    at *line*/*character* (0-based), or ("", 0, 0) if there is none."""
    lines = source.splitlines()
    if line < 0 or line >= len(lines):
        return ("", 0, 0)
    text = lines[line]
    col = min(max(character, 0), len(text))
    start = col
    while start > 0 and text[start - 1] in _WORD_CHARS:
        start -= 1
    end = col
    while end < len(text) and text[end] in _WORD_CHARS:
        end += 1
    word = text[start:end].strip(".")
    if not word:
        return ("", 0, 0)
    line_start = sum(len(l) + 1 for l in lines[:line])
    start += line_start + (len(text[start:end]) - len(text[start:end].lstrip(".")))
    end += line_start
    return (word, start, end)


def find_spans(source: str, word: str) -> list[tuple[int, int]]:
    """All byte-offset spans of *word* as a whole identifier (dots included)."""
    if not word:
        return []
    pattern = re.compile(_WORD_RE.format(re.escape(word)))
    return [(m.start(), m.end()) for m in pattern.finditer(source)]


def _uri_to_path(uri: str) -> Path:
    return Path(unquote(urlparse(uri).path))


def _base_dir(uri: str) -> str:
    path = _uri_to_path(uri)
    return str(path.parent if path.suffix else path)


def available_modules(base_dir: str) -> list[str]:
    """Dotted module names importable from *base_dir* (search path + stdlib)."""
    modules = set()
    for root in search_roots(base_dir):
        root = Path(root)
        if not root.is_dir():
            continue
        for path in root.rglob("*.sph"):
            parts = list(path.relative_to(root).with_suffix("").parts)
            if parts and parts[-1] == "__init__":
                parts = parts[:-1]
            if parts:
                modules.add(".".join(parts))
    return sorted(modules)


def module_exported_names(module: str, base_dir: str) -> list[Symbol]:
    """Symbols of *module* visible to `from module import ...` (export list if any)."""
    path = resolve_module(module, base_dir)
    if path is None:
        return []
    try:
        source = path.read_text(encoding="utf-8")
    except OSError:
        return []
    symbols = [s for s in symbols_of(source) if s.kind != "module"]
    try:
        statements = parse_statements(source)
    except SpinachError:
        statements = []
    export_names = None
    for stmt in statements:
        if isinstance(stmt, Export):
            export_names = None if stmt.star else list(stmt.names)
            break
    if export_names is not None:
        symbols = [s for s in symbols if s.name in export_names]
    return symbols


# ---------------------------------------------------------------------------
# Core request logic (pure functions over the source text, easy to test)
# ---------------------------------------------------------------------------

def _module_location(path: Path, name: Optional[str]) -> tuple[str, tuple[int, int], tuple[int, int]]:
    """Definition location inside a module file: the declaration of *name*
    when given and found, otherwise the start of the file."""
    uri = path.resolve().as_uri()
    if name:
        span = _module_decl_span(path, name)
        if span:
            starts = line_starts(_read(uri))
            return (uri, offset_to_pos(starts, span[0]), offset_to_pos(starts, span[1]))
    return (uri, (0, 0), (0, 0))


def _dotted_definition(
    word: str, symbols: list[Symbol], base_dir: str
) -> list[tuple[str, tuple[int, int], tuple[int, int]]]:
    """Definition of `module.attr`: jump into the module file at `attr`."""
    mod_binding, attr = word.rsplit(".", 1)
    for sym in symbols:
        if sym.name == mod_binding and sym.module:
            path = resolve_module(sym.module, base_dir)
            if path is None:
                return []
            return [_module_location(path, attr)]
    return []


def _plain_definition(
    word: str, symbols: list[Symbol], self_uri: str, base_dir: str, source: str
) -> list[tuple[str, tuple[int, int], tuple[int, int]]]:
    """Definition of a plain name: local declaration span, or into the module
    file for import bindings."""
    for sym in symbols:
        if sym.name != word:
            continue
        if sym.kind in ("module", "imported") and sym.module:
            path = resolve_module(sym.module, base_dir)
            if path is None:
                continue
            name = sym.import_name if sym.kind == "imported" else None
            return [_module_location(path, name)]
        if sym.span:
            starts = line_starts(source)
            return [
                (self_uri, offset_to_pos(starts, sym.span[0]), offset_to_pos(starts, sym.span[1]))
            ]
    return []


def definition_locations(
    source: str, self_uri: str, base_dir: str, line: int, character: int
) -> list[tuple[str, tuple[int, int], tuple[int, int]]]:
    """Definition targets for the word at *line*/*character*:
    a list of (uri, (start_line, start_char), (end_line, end_char))."""
    word, _, _ = word_at(source, line, character)
    if not word:
        return []
    symbols = symbols_of(source)
    if "." in word:
        return _dotted_definition(word, symbols, base_dir)
    return _plain_definition(word, symbols, self_uri, base_dir, source)


def _read(uri: str) -> str:
    try:
        return _uri_to_path(uri).read_text(encoding="utf-8")
    except OSError:
        return ""


def _module_decl_span(path: Path, name: str) -> Optional[tuple[int, int]]:
    try:
        source = path.read_text(encoding="utf-8")
    except OSError:
        return None
    for sym in symbols_of(source):
        if sym.name == name and sym.span:
            return sym.span
    return None


def reference_spans(source: str, line: int, character: int) -> list[tuple[int, int]]:
    """All occurrences of the word at *line*/*character* in *source*."""
    word, _, _ = word_at(source, line, character)
    return find_spans(source, word)


def completion_context(
    source: str, base_dir: str, line: int, character: int
) -> tuple[str, list]:
    """Return (context, extra_items) for completion at *line*/*character*.

    context is one of "from-import-items", "module", "default".
    """
    lines = source.splitlines()
    prefix = lines[line][:character] if 0 <= line < len(lines) else ""
    m = re.search(r"\bfrom\s+([A-Za-z0-9_.]+)\s+import\s+([A-Za-z0-9_]*)$", prefix)
    if m:
        return ("from-import-items", module_exported_names(m.group(1), base_dir))
    if re.search(r"\b(?:from|import)\s+([A-Za-z0-9_.]*)$", prefix):
        return ("module", available_modules(base_dir))
    return ("default", symbols_of(source))


# ---------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------

def _make_diagnostic(
    message: str,
    start_line: int,
    start_char: int,
    end_line: int,
    end_char: int,
) -> types.Diagnostic:
    """Build a single LSP error Diagnostic."""
    return types.Diagnostic(
        range=types.Range(
            start=types.Position(line=start_line, character=start_char),
            end=types.Position(line=end_line, character=end_char),
        ),
        message=message,
        severity=types.DiagnosticSeverity.Error,
        source=SERVER_NAME,
    )


def _semantic_diagnostic(message: str, source: str) -> types.Diagnostic:
    """Position a backend error at the first occurrence of the quoted name
    in the message, when there is one."""
    m = re.search(r"'([A-Za-z_][A-Za-z0-9_.]*)'", message)
    if m:
        spans = find_spans(source, m.group(1))
        if spans:
            starts = line_starts(source)
            s = offset_to_pos(starts, spans[0][0])
            e = offset_to_pos(starts, spans[0][1])
            return _make_diagnostic(message, s[0], s[1], e[0], e[1])
    return _make_diagnostic(message, 0, 0, 0, 0)


def _diagnostics_for(source: str) -> list[types.Diagnostic]:
    """Return LSP diagnostics for *source*: syntax errors with positions, then
    semantic errors (unknown names/gates, bad imports) from a full compile."""
    syntax_error = check_syntax(source)
    if syntax_error is not None:
        line, col, message = syntax_error
        return [_make_diagnostic(message, line, col, line, col + 1)]
    try:
        Spinach.create_circuit(source)
    except SpinachError as exc:
        return [_semantic_diagnostic(str(exc), source)]
    except Exception:  # pylint: disable=broad-except
        return []
    return []


def _publish(ls: LanguageServer, uri: str, source: str) -> None:
    """Parse *source* and push diagnostics for *uri* to the client."""
    diagnostics = _diagnostics_for(source)
    ls.text_document_publish_diagnostics(
        types.PublishDiagnosticsParams(uri=uri, diagnostics=diagnostics)
    )


# ---------------------------------------------------------------------------
# Lifecycle — document synchronisation
# ---------------------------------------------------------------------------

@server.feature(types.TEXT_DOCUMENT_DID_OPEN)
def did_open(ls: LanguageServer, params: types.DidOpenTextDocumentParams) -> None:
    """Validate a .sph document as soon as it is opened."""
    _publish(ls, params.text_document.uri, params.text_document.text)


@server.feature(types.TEXT_DOCUMENT_DID_CHANGE)
def did_change(ls: LanguageServer, params: types.DidChangeTextDocumentParams) -> None:
    """Re-validate on every content change (full sync: client sends all text)."""
    source = params.content_changes[-1].text
    _publish(ls, params.text_document.uri, source)


@server.feature(types.TEXT_DOCUMENT_DID_SAVE)
def did_save(ls: LanguageServer, params: types.DidSaveTextDocumentParams) -> None:
    """Re-validate when the document is saved."""
    doc = ls.workspace.get_text_document(params.text_document.uri)
    _publish(ls, params.text_document.uri, doc.source)


@server.feature(types.TEXT_DOCUMENT_DID_CLOSE)
def did_close(ls: LanguageServer, params: types.DidCloseTextDocumentParams) -> None:
    """Clear diagnostics when a document is closed."""
    ls.text_document_publish_diagnostics(
        types.PublishDiagnosticsParams(uri=params.text_document.uri, diagnostics=[])
    )


# ---------------------------------------------------------------------------
# Helpers for the request handlers
# ---------------------------------------------------------------------------

def _doc_source(ls: LanguageServer, uri: str) -> str:
    return ls.workspace.get_text_document(uri).source


def _span_range(starts: list[int], span: tuple[int, int]) -> types.Range:
    s = offset_to_pos(starts, span[0])
    e = offset_to_pos(starts, span[1])
    return types.Range(
        start=types.Position(line=s[0], character=s[1]),
        end=types.Position(line=e[0], character=e[1]),
    )


def _line_range(starts: list[int], source: str, offset: int) -> types.Range:
    lines = source.splitlines()
    line = offset_to_pos(starts, offset)[0]
    line_text = lines[line] if line < len(lines) else ""
    return types.Range(
        start=types.Position(line=line, character=0),
        end=types.Position(line=line, character=len(line_text)),
    )


# ---------------------------------------------------------------------------
# Document symbols (outline)
# ---------------------------------------------------------------------------

@server.feature(types.TEXT_DOCUMENT_DOCUMENT_SYMBOL)
def document_symbols(ls: LanguageServer, params: types.DocumentSymbolParams):
    """Outline of the declarations in the document."""
    source = _doc_source(ls, params.text_document.uri)
    starts = line_starts(source)
    result = []
    for sym in symbols_of(source):
        if sym.span is None:
            continue
        result.append(
            types.DocumentSymbol(
                name=sym.name,
                kind=_SYMBOL_KINDS.get(sym.kind, types.SymbolKind.Variable),
                range=_line_range(starts, source, sym.span[0]),
                selection_range=_span_range(starts, sym.span),
                detail=sym.detail,
                children=[],
            )
        )
    return result


# ---------------------------------------------------------------------------
# Go-to-definition
# ---------------------------------------------------------------------------

@server.feature(types.TEXT_DOCUMENT_DEFINITION)
def definition(ls: LanguageServer, params: types.DefinitionParams):
    """Jump to the declaration of the name under the cursor (local declarations
    and imported names — the latter resolve into the module file)."""
    uri = params.text_document.uri
    source = _doc_source(ls, uri)
    targets = definition_locations(
        source, uri, _base_dir(uri), params.position.line, params.position.character
    )
    return [
        types.Location(
            uri=u,
            range=types.Range(
                start=types.Position(line=s[0], character=s[1]),
                end=types.Position(line=e[0], character=e[1]),
            ),
        )
        for u, s, e in targets
    ]


# ---------------------------------------------------------------------------
# References + rename
# ---------------------------------------------------------------------------

@server.feature(types.TEXT_DOCUMENT_REFERENCES)
def references(ls: LanguageServer, params: types.ReferenceParams):
    """All occurrences of the name under the cursor in this document."""
    uri = params.text_document.uri
    source = _doc_source(ls, uri)
    starts = line_starts(source)
    spans = reference_spans(source, params.position.line, params.position.character)
    if not params.context.include_declaration:
        decl_spans = {s.span for s in symbols_of(source) if s.span}
        spans = [sp for sp in spans if sp not in decl_spans]
    return [types.Location(uri=uri, range=_span_range(starts, sp)) for sp in spans]


@server.feature(types.TEXT_DOCUMENT_RENAME)
def rename(ls: LanguageServer, params: types.RenameParams):
    """Rename the name under the cursor everywhere in this document."""
    uri = params.text_document.uri
    source = _doc_source(ls, uri)
    starts = line_starts(source)
    spans = reference_spans(source, params.position.line, params.position.character)
    edits = [
        types.TextEdit(range=_span_range(starts, sp), new_text=params.new_name) for sp in spans
    ]
    return types.WorkspaceEdit(changes={uri: edits})


# ---------------------------------------------------------------------------
# Completion
# ---------------------------------------------------------------------------

@server.feature(
    types.TEXT_DOCUMENT_COMPLETION,
    types.CompletionOptions(trigger_characters=[" ", "|", ":", ".", ","]),
)
def completions(ls: LanguageServer, params: types.CompletionParams) -> types.CompletionList:
    """Context-aware completion: modules after import/from, exported names
    after `from m import`, otherwise gates, keywords and declared names."""
    uri = params.text_document.uri
    source = _doc_source(ls, uri)
    context, extra = completion_context(
        source, _base_dir(uri), params.position.line, params.position.character
    )
    items = []
    if context == "module":
        items = [
            types.CompletionItem(
                label=mod,
                kind=types.CompletionItemKind.Module,
                detail="module",
                insert_text=mod,
            )
            for mod in extra
        ]
    elif context == "from-import-items":
        items = [
            types.CompletionItem(
                label=sym.name,
                kind=_COMPLETION_KINDS.get(sym.kind, types.CompletionItemKind.Variable),
                detail=sym.detail,
                insert_text=sym.name,
            )
            for sym in extra
        ]
    else:
        items = [
            types.CompletionItem(
                label=name,
                kind=types.CompletionItemKind.Function,
                detail=_GATES[name][0],
                documentation=types.MarkupContent(
                    kind=types.MarkupKind.Markdown,
                    value=_GATES[name][1],
                ),
                insert_text=name,
            )
            for name in _GATE_NAMES
        ]
        items += [
            types.CompletionItem(
                label=kw, kind=types.CompletionItemKind.Keyword, insert_text=kw
            )
            for kw in _KEYWORDS
        ]
        items += [
            types.CompletionItem(
                label=sym.name,
                kind=_COMPLETION_KINDS.get(sym.kind, types.CompletionItemKind.Variable),
                detail=sym.detail,
                insert_text=sym.name,
            )
            for sym in extra
        ]
    return types.CompletionList(is_incomplete=False, items=items)


# ---------------------------------------------------------------------------
# Hover
# ---------------------------------------------------------------------------

@server.feature(types.TEXT_DOCUMENT_HOVER)
def hover(ls: LanguageServer, params: types.HoverParams) -> Optional[types.Hover]:
    """Markdown hover: gate reference docs for gates, declaration info for
    user-declared names (qubits, bits, lists, pipelines, imports)."""
    uri = params.text_document.uri
    source = _doc_source(ls, uri)
    pos = params.position
    word, start, end = word_at(source, pos.line, pos.character)
    if not word:
        return None
    rng = _span_range(line_starts(source), (start, end))

    gate = _GATES.get(word.upper())
    if gate:
        sig, desc = gate
        return types.Hover(
            contents=types.MarkupContent(
                kind=types.MarkupKind.Markdown,
                value=f"```spinach\n{sig}\n```\n\n{desc}",
            ),
            range=rng,
        )

    for sym in symbols_of(source):
        if sym.name == word and sym.span:
            line_text = source.splitlines()[offset_to_pos(line_starts(source), sym.span[0])[0]]
            return types.Hover(
                contents=types.MarkupContent(
                    kind=types.MarkupKind.Markdown,
                    value=f"**{sym.kind}** — `{sym.detail}`\n\n```spinach\n{line_text.strip()}\n```",
                ),
                range=rng,
            )
    return None


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def start_lsp_server() -> None:
    """Start the SpinachLang LSP server on stdio.

    This is the function called by the ``spinachlang-lsp`` console script.
    Editors connect to it via the standard LSP stdio transport.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )
    logger.info("Starting %s v%s", SERVER_NAME, SERVER_VERSION)
    server.start_io()
