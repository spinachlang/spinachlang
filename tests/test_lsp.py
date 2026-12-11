"""Tests for the SpinachLang LSP server.

These tests exercise the pure-Python helpers exposed by ``spinachlang.lsp``
without requiring the compiled pytket native extension: lightweight stubs are
installed into ``sys.modules`` before the package is imported so that the
pytket-dependent parts of the package load without error.
"""

import sys
from unittest.mock import MagicMock

# ---------------------------------------------------------------------------
# Stub pytket *only if it is not installed*, and do so *before* importing
# spinachlang so the backend / types modules can be imported without the
# compiled C extension being present. The LSP server only needs
# spinach_parser plus the AST modules.
# ---------------------------------------------------------------------------
try:
    # If pytket is installed, use the real package and avoid injecting
    # MagicMock stubs into sys.modules so other tests are not affected.
    import pytket  # type: ignore[unused-import]
except ImportError:
    # pytket is not available: install lightweight MagicMock stubs into
    # sys.modules so that spinachlang.lsp and its dependencies import cleanly.
    for _mod in (
        "pytket",
        "pytket._tket",
        "pytket._tket.architecture",
        "pytket.architecture",
        "pytket.circuit",
        "pytket.backends",
        "pytket.passes",
        "pytket.predicates",
        "pytket.extensions",
        "pytket.extensions.cirq",
        "pytket.extensions.pyquil",
        "pytket.extensions.qiskit",
        "pytket.extensions.pennylane",
        "pytket.extensions.braket",
        "pytket.extensions.qir",
        "pytket.qasm",
        "pytket.qasm.qasm",
    ):
        sys.modules.setdefault(_mod, MagicMock())

    # Make `from pytket import Circuit, Qubit, Bit` resolve to MagicMock instances.
    _pytket_stub = sys.modules["pytket"]
    _pytket_stub.Circuit = MagicMock(name="Circuit")
    _pytket_stub.Qubit = MagicMock(name="Qubit")
    _pytket_stub.Bit = MagicMock(name="Bit")

    # Ensure `pytket.extensions` behaves as a real package so attribute access
    # like `pytket.extensions.cirq` resolves without AttributeError.
    _ext_stub = sys.modules["pytket.extensions"]
    _ext_stub.cirq = sys.modules["pytket.extensions.cirq"]
    _ext_stub.pyquil = sys.modules["pytket.extensions.pyquil"]

# ---------------------------------------------------------------------------

import pytest  # noqa: E402  (must come after sys.modules patching)

from spinachlang.lsp import (  # noqa: E402
    _GATE_NAMES,
    _GATES,
    _diagnostics_for,
    SERVER_NAME,
    SERVER_VERSION,
    server,
)
from lsprotocol import types  # noqa: E402


# ---------------------------------------------------------------------------
# _diagnostics_for — diagnostics helper
# ---------------------------------------------------------------------------

VALID_SOURCE = """\
q0 : q 0
q1 : q 1
bell : H | CX(q1)
q0 -> bell
"""

INVALID_SOURCE_BAD_CHAR = "q0 : q 0\n@@@ garbage"
INVALID_SOURCE_EOF = "q0 : q"   # incomplete qubit declaration


class TestDiagnosticsFor:
    """Unit tests for _diagnostics_for()."""

    def test_valid_source_returns_empty(self):
        """Well-formed source must produce zero diagnostics."""
        diags = _diagnostics_for(VALID_SOURCE)
        assert diags == []

    def test_invalid_source_returns_error(self):
        """Bad syntax must produce at least one Error diagnostic."""
        diags = _diagnostics_for(INVALID_SOURCE_BAD_CHAR)
        assert len(diags) >= 1
        assert all(d.severity == types.DiagnosticSeverity.Error for d in diags)

    def test_diagnostic_has_source_tag(self):
        """Every diagnostic must carry the server name as its source."""
        diags = _diagnostics_for(INVALID_SOURCE_BAD_CHAR)
        assert all(d.source == SERVER_NAME for d in diags)

    def test_diagnostic_range_is_valid(self):
        """Diagnostic range must have non-negative line and character values."""
        diags = _diagnostics_for(INVALID_SOURCE_BAD_CHAR)
        for d in diags:
            assert d.range.start.line >= 0
            assert d.range.start.character >= 0
            assert d.range.end.line >= 0
            assert d.range.end.character >= 0

    def test_eof_error_is_caught(self):
        """Incomplete source must produce a diagnostic rather than crashing."""
        diags = _diagnostics_for(INVALID_SOURCE_EOF)
        assert len(diags) >= 1

    def test_empty_source_returns_no_diagnostics(self):
        """Empty / comment-only source is a valid empty program."""
        assert _diagnostics_for("") == []
        assert _diagnostics_for("# just a comment\n") == []

    def test_message_is_non_empty(self):
        """Every diagnostic must carry a human-readable message."""
        diags = _diagnostics_for(INVALID_SOURCE_BAD_CHAR)
        assert all(d.message for d in diags)


# ---------------------------------------------------------------------------
# Gate catalogue
# ---------------------------------------------------------------------------

class TestGateCatalogue:
    """Sanity checks for the gate catalogue used by completions and hover."""

    @pytest.mark.parametrize("name", ["H", "X", "Y", "Z", "CX", "RX", "RY", "RZ", "SWAP"])
    def test_common_gates_present(self, name: str):
        """Core quantum gates must appear in the catalogue."""
        assert name in _GATES

    def test_all_entries_have_sig_and_desc(self):
        """Every gate entry must have a non-empty signature and description."""
        for name, (sig, desc) in _GATES.items():
            assert sig, f"{name} has empty signature"
            assert desc, f"{name} has empty description"

    def test_gate_names_sorted(self):
        """_GATE_NAMES must be sorted for deterministic completion ordering."""
        assert _GATE_NAMES == sorted(_GATE_NAMES)


# ---------------------------------------------------------------------------
# Server identity
# ---------------------------------------------------------------------------

class TestServerIdentity:
    """Verify server metadata is correctly wired."""

    def test_server_name(self):
        assert SERVER_NAME == "spinachlang-lsp"

    def test_server_version_matches(self):
        assert SERVER_VERSION == server.version

    def test_server_name_matches(self):
        assert SERVER_NAME == server.name



# ---------------------------------------------------------------------------
# LSP v2: symbols, positions, definition/references, completion context
# ---------------------------------------------------------------------------

from spinachlang.lsp import (  # noqa: E402
    available_modules,
    completion_context,
    definition_locations,
    find_spans,
    line_starts,
    module_exported_names,
    offset_to_pos,
    reference_spans,
    symbols_of,
    word_at,
)

SAMPLE = (
    "q0 : q 0\n"
    "b0 : b 0\n"
    "pair : [q0, 1]\n"
    "rot(t) : RZ(t) | RX(t)\n"
    "import adder as add\n"
    "from bell import bell\n"
    "q0 -> rot(0.5)\n"
)


class TestSymbolsOf:
    def test_kinds_and_names(self):
        syms = symbols_of(SAMPLE)
        by_name = {s.name: s for s in syms}
        assert by_name["q0"].kind == "qubit"
        assert by_name["b0"].kind == "bit"
        assert by_name["pair"].kind == "list"
        assert by_name["rot"].kind == "pipeline"
        assert by_name["add"].kind == "module"
        assert by_name["add"].module == "adder"
        assert by_name["bell"].kind == "imported"
        assert by_name["bell"].module == "bell"
        assert by_name["bell"].import_name == "bell"

    def test_spans_point_at_the_name(self):
        for sym in symbols_of(SAMPLE):
            assert sym.span is not None
            assert SAMPLE[sym.span[0]:sym.span[1]] == sym.name

    def test_invalid_source_yields_no_symbols(self):
        assert symbols_of("q0 : q\n@@@") == []


class TestPositions:
    def test_word_at(self):
        word, s, e = word_at("q0 -> CX(q1)\n", 0, 9)
        assert word == "q1" and (s, e) == (9, 11)

    def test_word_at_dotted(self):
        source = "grp -> b.q0\n"
        word, s, e = word_at(source, 0, 8)
        assert word == "b.q0"
        assert source[s:e] == "b.q0"

    def test_offset_pos_roundtrip(self):
        source = "ab\ncde\nfghi\n"
        starts = line_starts(source)
        assert offset_to_pos(starts, 0) == (0, 0)
        assert offset_to_pos(starts, 3) == (1, 0)
        assert offset_to_pos(starts, 9) == (2, 2)

    def test_find_spans_whole_word(self):
        source = "q0 : q 0\nq0x -> X\nqs : [q0]\nq0 -> X\n"
        spans = find_spans(source, "q0")
        assert len(spans) == 3  # decl, list item, action target — not q0x
        assert all(source[s:e] == "q0" for s, e in spans)


class TestDefinitionAndReferences:
    def test_local_definition(self):
        locs = definition_locations(SAMPLE, "file:///t.sph", ".", 6, 7)  # rot(0.5)
        assert len(locs) == 1
        uri, s, e = locs[0]
        assert uri == "file:///t.sph"
        assert SAMPLE.splitlines()[s[0]][s[1]:e[1]] == "rot"

    def test_from_import_definition_jumps_into_module_file(self, tmp_path):
        source = "from bell import bell\nalice : q 0\nbob : q 1\nalice -> bell(bob)\n"
        locs = definition_locations(source, "file:///t.sph", str(tmp_path), 3, 11)
        assert len(locs) == 1
        uri, s, e = locs[0]
        assert uri.endswith("/stdlib/bell.sph")
        assert uri.startswith("file://")
        # the target span must cover the `bell` declaration inside bell.sph
        from pathlib import Path
        from urllib.parse import unquote, urlparse
        mod_text = Path(unquote(urlparse(uri).path)).read_text()
        assert mod_text.splitlines()[s[0]][s[1]:e[1]] == "bell"

    def test_dotted_definition(self, tmp_path):
        source = "import bell as b\nq0 : q 0\nq0 -> b.bell(1)\n"
        locs = definition_locations(source, "file:///t.sph", str(tmp_path), 2, 10)
        assert len(locs) == 1
        assert locs[0][0].endswith("/stdlib/bell.sph")

    def test_reference_spans(self):
        source = "q0 : q 0\nq1 : q 1\nqs : [q0, q1]\nq0 -> X\nq1 -> CX(q0)\n"
        spans = reference_spans(source, 0, 0)
        assert len(spans) == 4
        assert all(source[s:e] == "q0" for s, e in spans)


class TestCompletionContext:
    def test_default_context_has_symbols(self, tmp_path):
        context, extra = completion_context("q0 : q 0\nq0 -> X\n", str(tmp_path), 1, 6)
        assert context == "default"
        assert any(s.name == "q0" for s in extra)

    def test_module_context_after_from(self, tmp_path):
        context, extra = completion_context("from ", str(tmp_path), 0, 5)
        assert context == "module"
        assert "bell" in extra and "adder" in extra

    def test_module_context_after_import(self, tmp_path):
        context, extra = completion_context("import ad", str(tmp_path), 0, 9)
        assert context == "module"
        assert "adder" in extra

    def test_from_import_items(self, tmp_path):
        context, extra = completion_context("from bell import ", str(tmp_path), 0, 17)
        assert context == "from-import-items"
        assert [s.name for s in extra] == ["bell"]

    def test_available_modules_includes_stdlib(self, tmp_path):
        mods = available_modules(str(tmp_path))
        for m in ("bell", "ghz", "qft", "adder", "compare"):
            assert m in mods

    def test_module_exported_names_respects_export_list(self, tmp_path):
        syms = module_exported_names("adder", str(tmp_path))
        assert {s.name for s in syms} == {"full_adder", "adder2", "adder3", "adder4"}


class TestSemanticDiagnosticPosition:
    def test_unknown_gate_positioned_at_name(self):
        diags = _diagnostics_for("q0 : q 0\nq0 -> NOPE\n")
        assert len(diags) == 1
        d = diags[0]
        assert d.range.start.line == 1
        assert d.range.start.character == 6
        assert d.range.end.character == 10
        assert "NOPE" in d.message

    def test_unknown_name_positioned(self):
        diags = _diagnostics_for("q0 : q 0\nq0 -> missing_pipe\n")
        assert len(diags) == 1
        assert diags[0].range.start.line == 1
        assert diags[0].range.start.character == 6


# ---------------------------------------------------------------------------
# End-to-end: real server over stdio
# ---------------------------------------------------------------------------

class TestLspServerEndToEnd:
    def _session(self):
        import json
        import select
        import subprocess

        proc = subprocess.Popen(
            [sys.executable, "-m", "spinachlang.lsp_main"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )

        def send(msg):
            body = json.dumps(msg).encode()
            proc.stdin.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
            proc.stdin.flush()

        def read(timeout=15):
            if not select.select([proc.stdout], [], [], timeout)[0]:
                raise TimeoutError("LSP server did not respond")
            headers = {}
            while True:
                line = proc.stdout.readline().decode().strip()
                if not line:
                    break
                k, v = line.split(":", 1)
                headers[k.strip()] = v.strip()
            return json.loads(proc.stdout.read(int(headers["Content-Length"])))

        return proc, send, read

    def test_initialize_capabilities_and_definition(self):
        proc, send, read = self._session()
        try:
            send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"processId": None, "rootUri": None, "capabilities": {}}})
            resp = read()
            caps = resp["result"]["capabilities"]
            for cap in ("hoverProvider", "definitionProvider", "referencesProvider",
                        "renameProvider", "documentSymbolProvider", "completionProvider",
                        "textDocumentSync"):
                assert cap in caps, f"missing capability {cap}"
            send({"jsonrpc": "2.0", "method": "initialized", "params": {}})

            source = "q0 : q 0\nq0 -> NOPE\n"
            send({"jsonrpc": "2.0", "method": "textDocument/didOpen",
                  "params": {"textDocument": {"uri": "file:///t.sph", "languageId": "spinach",
                                              "version": 1, "text": source}}})
            while True:
                msg = read()
                if msg.get("method") == "textDocument/publishDiagnostics":
                    diags = msg["params"]["diagnostics"]
                    assert len(diags) == 1
                    assert diags[0]["range"]["start"] == {"line": 1, "character": 6}
                    break

            send({"jsonrpc": "2.0", "id": 2, "method": "textDocument/definition",
                  "params": {"textDocument": {"uri": "file:///t.sph"},
                             "position": {"line": 0, "character": 0}}})
            msg = read()
            assert msg["id"] == 2 and msg["result"], "definition returned nothing"
            assert msg["result"][0]["uri"] == "file:///t.sph"
            assert msg["result"][0]["range"]["start"] == {"line": 0, "character": 0}

            send({"jsonrpc": "2.0", "id": 3, "method": "textDocument/documentSymbol",
                  "params": {"textDocument": {"uri": "file:///t.sph"}}})
            msg = read()
            assert msg["id"] == 3
            assert [s["name"] for s in msg["result"]] == ["q0"]

            send({"jsonrpc": "2.0", "id": 4, "method": "textDocument/rename",
                  "params": {"textDocument": {"uri": "file:///t.sph"},
                             "position": {"line": 0, "character": 0}, "newName": "qubit0"}})
            msg = read()
            edits = msg["result"]["changes"]["file:///t.sph"]
            assert len(edits) == 2  # declaration + use on line 2
            assert all(e["newText"] == "qubit0" for e in edits)

            send({"jsonrpc": "2.0", "id": 5, "method": "shutdown", "params": None})
            read()
            send({"jsonrpc": "2.0", "method": "exit"})
        finally:
            proc.wait(timeout=10)
        assert proc.returncode == 0
