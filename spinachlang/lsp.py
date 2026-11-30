"""SpinachLang Language Server Protocol (LSP) server.

Provides real-time diagnostics, hover documentation, and completion
for .sph source files via the Language Server Protocol.

Protocol layer: pygls 2.x with lsprotocol
Transport    : stdio (default) or TCP
"""

from __future__ import annotations

import logging
from importlib.metadata import PackageNotFoundError, version as _pkg_version
from typing import Optional

from lark import UnexpectedCharacters, UnexpectedEOF, UnexpectedToken
from lsprotocol import types
from pygls.lsp.server import LanguageServer

from .errors import SpinachError
from .parser import Parser
from .spinach import Spinach

# ---------------------------------------------------------------------------
# Server identity
# ---------------------------------------------------------------------------
SERVER_NAME = "spinachlang-lsp"
try:
    SERVER_VERSION = _pkg_version("spinachlang")
except PackageNotFoundError:
    SERVER_VERSION = "0.5.0"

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

# Sorted gate names for stable completion lists
_GATE_NAMES: list[str] = sorted(_GATES)

# ---------------------------------------------------------------------------
# LSP server instance
# ---------------------------------------------------------------------------
server = LanguageServer(
    name=SERVER_NAME,
    version=SERVER_VERSION,
    text_document_sync_kind=types.TextDocumentSyncKind.Full,
)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _diagnostics_for(source: str) -> list[types.Diagnostic]:  # pylint: disable=too-many-return-statements
    """Parse *source* with the Spinach frontend and return LSP diagnostics.

    Parameters
    ----------
    source:
        Full text of the .sph document.

    Returns
    -------
    list[types.Diagnostic]
        Empty when the source is syntactically valid; one or more error
        diagnostics otherwise.
    """
    try:
        Parser.get_tree(source)
    except UnexpectedCharacters as exc:
        line = max(0, exc.line - 1)
        col = max(0, exc.column - 1)
        lines = source.splitlines()
        char = lines[line][col] if line < len(lines) and col < len(lines[line]) else ""
        msg = f"Unexpected character '{char}'"
        if exc.allowed:
            msg += f". Expected one of: {', '.join(sorted(exc.allowed))}"
        return [_make_diagnostic(msg, line, col, col + 1)]

    except UnexpectedToken as exc:
        line = max(0, exc.line - 1)
        col = max(0, exc.column - 1)
        token = exc.token
        token_str = str(token)
        msg = f"Unexpected token '{token_str}'"
        if exc.expected:
            msg += f". Expected one of: {', '.join(sorted(exc.expected))}"

        # Prefer token position metadata to compute the diagnostic range.
        if hasattr(token, "end_column") and getattr(token, "end_column") is not None:
            # Lark columns are 1-based; convert to 0-based exclusive end index.
            end_col = max(0, token.end_column - 1)
        else:
            # Fallback: use the length of the token's raw value if available,
            # otherwise the string representation.
            token_text = getattr(token, "value", token_str)
            end_col = col + len(token_text)

        return [_make_diagnostic(msg, line, col, end_col)]

    except UnexpectedEOF as exc:
        lines = source.splitlines()
        last_line = max(0, len(lines) - 1)
        last_col = len(lines[last_line]) if lines else 0
        msg = "Unexpected end of file"
        if exc.expected:
            msg += f". Expected one of: {', '.join(sorted(exc.expected))}"
        return [_make_diagnostic(msg, last_line, last_col, last_col)]

    except Exception:  # pylint: disable=broad-except
        logger.exception("Unexpected internal error during parsing")
        return [_make_diagnostic("Internal parser error; see server logs for details.", 0, 0, 0)]

    try:
        Spinach.create_circuit(source)
    except SpinachError as exc:
        return [_make_diagnostic(str(exc), 0, 0, 0)]
    except Exception:  # pylint: disable=broad-except
        return []
    return []


def _make_diagnostic(
    message: str,
    start_line: int,
    start_char: int,
    end_char: int,
) -> types.Diagnostic:
    """Build a single LSP error Diagnostic."""
    return types.Diagnostic(
        range=types.Range(
            start=types.Position(line=start_line, character=start_char),
            end=types.Position(line=start_line, character=end_char),
        ),
        message=message,
        severity=types.DiagnosticSeverity.Error,
        source=SERVER_NAME,
    )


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
    """Re-validate on every incremental or full content change."""
    # With TextDocumentSyncKind.Full the client always sends the entire text.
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
# Completion
# ---------------------------------------------------------------------------

@server.feature(
    types.TEXT_DOCUMENT_COMPLETION,
    types.CompletionOptions(trigger_characters=[" ", "|", ":"]),
)
def completions(
    _ls: LanguageServer,
    _params: types.CompletionParams,
) -> types.CompletionList:
    """Return completion items for all built-in quantum gates.

    Gate names are always UPPER_CASE in SpinachLang grammar (UPPER_NAME
    terminal), so every item is inserted as uppercase.
    """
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
    return types.CompletionList(is_incomplete=False, items=items)


# ---------------------------------------------------------------------------
# Hover
# ---------------------------------------------------------------------------

@server.feature(types.TEXT_DOCUMENT_HOVER)
def hover(
    ls: LanguageServer,
    params: types.HoverParams,
) -> Optional[types.Hover]:
    """Return markdown hover documentation for the gate under the cursor.

    Recognises both the exact case used in the source and the uppercase
    canonical form (e.g. ``cx`` and ``CX`` both resolve to the CX entry).
    """
    doc = ls.workspace.get_text_document(params.text_document.uri)
    lines = doc.source.splitlines()
    pos = params.position

    if pos.line >= len(lines):
        return None

    line_text = lines[pos.line]
    col = pos.character

    # Expand word boundary around the cursor position
    start = col
    while start > 0 and (line_text[start - 1].isalnum() or line_text[start - 1] == "_"):
        start -= 1
    end = col
    while end < len(line_text) and (line_text[end].isalnum() or line_text[end] == "_"):
        end += 1

    word = line_text[start:end]
    if not word:
        return None

    entry = _GATES.get(word.upper())
    if entry is None:
        return None

    sig, desc = entry
    return types.Hover(
        contents=types.MarkupContent(
            kind=types.MarkupKind.Markdown,
            value=f"```spinach\n{sig}\n```\n\n{desc}",
        ),
        range=types.Range(
            start=types.Position(line=pos.line, character=start),
            end=types.Position(line=pos.line, character=end),
        ),
    )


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
