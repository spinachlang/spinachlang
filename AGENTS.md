# AGENTS.md — SpinachLang Codebase Guide

## Architecture Overview

SpinachLang is a quantum programming language compiler with a strict 5-stage pipeline:

```
.sph source
  → parse_statements()                         [spinachlang/parser.py]
      Rust parser (spinach_parser, vendored in spinach-parser/) → JSON → json_ast.build()
  → list[Pydantic AST nodes]                  [spinachlang/spinach_types.py]
  → Backend.compile_to_circuit()               [spinachlang/backend.py]
  → pytket.Circuit
  → format-specific string (QASM/JSON/Cirq/Quil)
```

The public entry point is `Spinach.compile(code, language)` in `spinach.py`. The `__init__.py` re-exports `compile_code` and `create_tket_circuit` as the Python API.

---

## Spinach Language Syntax Quick Reference

```spinach
# Declarations (lowercase names)
tom  : q 0          # qubit at register index 0 → Qubit("q", 0)
flag : b 0          # classical bit → Bit("c", 0)
grp  : [tom, alice] # list alias
bell : H | CX(1)    # named instruction (gate pipeline)

# Actions
tom -> H            # apply gate H to qubit "tom"
0 -> 3 X            # apply X gate 3 times to qubit index 0
* -> M              # apply to ALL qubits in circuit
[tom, alice] -> H   # apply to list
tom -> H | CX(1)    # gate pipeline
tom -> bell <-      # run named instruction in reverse

# Conditional
tom -> X if flag
tom -> X if flag else Z
```

**Naming rules (from `grammar.lark`):**
- User-defined names (`NAME`): lowercase start — `[a-z][a-zA-Z0-9_]*`
- Gate names (`UPPER_NAME`): uppercase start — `[A-Z][A-Z0-9]*`
- `F`-prefixed gates (`FCX`, `FCY`, `FCZ`, `FCH`) swap control/target vs. their standard counterparts

---

## Backend Gate Dispatch Pattern

New gates are added in two steps in `backend.py`:

1. **Write a handler** — `@staticmethod __handle_<gate>_gate(c, target, args, cond)` (single-target; wraps into multi-target via `_per_target`).
2. **Register in `__qubit_dispatch`** (or `__bit_dispatch` for classical ops) — a dict mapping the gate name string to the wrapped handler.

Group handlers (`MEASURE`/`BARRIER`) receive the full target list and must NOT be wrapped with `_per_target`.

The `cond` argument is `{"condition_bits": [bit], "condition_value": 0|1}` or `None`; always passed as `**cond` to PyTKET methods.

---

## PyTKET Register Conventions

| SpinachLang concept | PyTKET object              |
|---------------------|----------------------------|
| `q 0`               | `Qubit("q", 0)`            |
| `b 0`               | `Bit("c", 0)`              |
| Circuit default     | `Circuit()` (no named regs)|

Always use `Backend.DEFAULT_QUBIT_REGISTER = "q"` and `DEFAULT_BIT_REGISTER = "c"` constants; never hard-code `"q"` or `"c"` in new code.

---

## Developer Workflows

```bash
# Install for development
uv venv && source .venv/bin/activate
uv pip install .                        # core
uv pip install ".[pyquil]"             # optional: Quil output (Python <=3.12 only)

# Run the compiler
spinachlang -l qasm path/to/file.sph
cat prog.sph | spinachlang -l json -   # stdin → stdout

# Run tests
pytest                                  # all tests
pytest tests/test_compiler.py -v       # specific module

# Run LSP server (stdio, for editors)
spinachlang-lsp
spinachlang-lsp --tcp --port 2087      # TCP mode for debugging

# Build distribution
python -m build
twine check dist/*
```

**NixOS only**: always run inside `nix-shell` (sets `LD_LIBRARY_PATH` for PyTKET's C++ shared library `libstdc++.so.6`). See `shell.nix`.

---

## Key Patterns & Conventions

### Rust parser (the only parser)
`parse_statements()` in `parser.py` calls `spinach_parser.parse` (JSON → AST nodes via `json_ast.build`); `check_syntax()` wraps `spinach_parser.try_parse` for LSP diagnostics with line/col. The grammar is vendored in this repo at `spinach-parser/` (LALRPOP + hand-written contextual lexer), installed from the local path — no external parser package. Declaration/import statements carry a `span: [start, end]` byte-offset field (models in `spinach_types.py`), which `lsp.py` converts to line/col for go-to-definition, references, rename and the outline. `lsp.py` also resolves modules via `importer.resolve_module`/`search_roots` (definition into module files, module completion) and positions semantic diagnostics at the quoted name in the error. Editor extensions live in the spinachlang-lsp repo (VS Code + Neovim + others).

### Pydantic models with PyTKET types
All AST node models in `spinach_types.py` use `class Config: arbitrary_types_allowed = True` because `Qubit` and `Bit` are C++ extension types Pydantic cannot introspect normally.

### Imports (Python-style)
`import a.b [as x]`, `from a.b import x [as y], ...` / `*`, and `export : [...]` / `export : *` in library files. The bundled stdlib lives in `spinachlang/stdlib/` (`bell`, `ghz`, `qft`, `adder`, `compare`; last search root in `importer.search_roots`, packaged via `[tool.setuptools.package-data]`). Resolved by `importer.py` (file dir → cwd → `SPINACH_PATH`; `a/b/c.sph` or `a/b/c/__init__.sph`; cached per compilation; cycles rejected). Imported files contribute declarations only — their actions never run. Dotted refs (`m.thing`) resolve through `ModuleNamespace` in `Backend.__lookup_scoped`; pipelines imported via `from` carry their module scope on `GatePipeline.scope` so their inner names resolve in the module. `compile_to_circuit(ast_nodes, base_dir=".")`; the CLI passes the source file's directory. Newer abstractions: parameterized pipelines (`name(p) : ...`, call `t -> name(args)` — one fewer arg binds the target to the first param; `__substitute` rewrites args), quantum control `~` (`ControlledPart` → `QControlBox` via `__apply_controlled`), rich conditions (`Cond` AST → pytket `logic_exp`, `__build_cond`/`__compare_expr`; plain `if b` keeps the legacy `condition_bits` path), symbolic angles (undeclared arg names become `sympy.Symbol` via `__symbol_table`, bound by `Backend.bind_symbols`), `MX`/`MY`/`MZ` basis measurement, `PREP([...])` state preparation (`StatePreparationBox`, big-endian target order: the first target qubit is the most significant bit of the amplitude index). CLI: `--set name=value`, `--max-qubits`, `--max-depth`.

### Two-pass AST processing
`Backend.compile_to_circuit()` first registers all declarations into `index` (a flat `dict[str, Qubit | Bit | GatePipeline | list]` — the symbol table; duplicates are rejected and declared qubits/bits are added to the circuit immediately), then executes actions in source order with `match/case`.

### Reverse (`<-`) is the adjoint
A named pipeline used with `<-` runs as its unitary inverse: parts in reverse order, each gate replaced by its adjoint (`Backend.__adjoint_gate_call` — self-adjoint gates, name swaps like S↔ST, negated angles, TK1/U2/U3 permutations). Non-unitary ops (M, RESET, SET, AND, …) raise `SpinachError` in a reversed pipeline. Cyclic instruction references are detected via a `seen` set and raise `SpinachError`.

### Optional backend imports
`compile_to_cirq_python` and `compile_to_quil` import `pytket.extensions.*` inside the function body and raise `ImportError` with an install hint if missing. Follow this pattern for any new optional backend.

### Errors and exit codes
User-facing compile errors raise `SpinachError` (a `ValueError` subclass, `spinachlang/errors.py`); `main.py` catches it (plus Lark `UnexpectedInput`/`VisitError`) and exits with `ExitCode.INVALID_INPUT`. CLI errors always call `sys.exit(ExitCode.<CODE>)` (defined in `exit_code.py`). Never use bare integer exit codes.

---

## Test Organization

| File | What it tests |
|------|---------------|
| `test_compiler.py` | `Backend.compile_to_circuit()` using manually constructed AST nodes |
| `test_ast_builder.py` | `AstBuilder` transformer rules |
| `test_spinach_front.py` | End-to-end: `.sph` source → circuit via `Spinach.create_circuit()` |
| `test_critical_features.py` | Conditional actions, list targets, repeat counts |
| `test_extended_gates.py` | FCX/FCY/CCX/SWAP/rotation gates |
| `test_high_features.py` | Named instructions, reverse pipelines, wildcard `*` |
| `test_lsp.py` | LSP: diagnostics, symbols, definition/references/rename, completion contexts + stdio end-to-end |

Tests in `test_compiler.py` build AST nodes directly — useful for isolating backend logic without the parser. End-to-end tests prefer raw `.sph` strings via `Spinach.create_circuit()`.

---

## Key Files

| Path | Purpose |
|------|---------|
| `spinachlang/parser.py` | `parse_statements` / `check_syntax` over the Rust parser |
| `spinachlang/json_ast.py` | JSON (from the Rust parser) → AST nodes |
| `spinachlang/importer.py` | module resolution, `SPINACH_PATH`, caches, export lists |
| `spinachlang/errors.py` | `SpinachError` — user-facing compile errors |
| `spinachlang/spinach_types.py` | All AST node Pydantic models |
| `spinachlang/backend.py` | Gate dispatch tables + circuit builder |
| `spinachlang/spinach.py` | Thin façade wiring parser → AST → backend |
| `spinachlang-algorithms/*.sph` | Reference algorithm implementations |
| `pyproject.toml` | Pinned exact dependency versions (intentional) |

