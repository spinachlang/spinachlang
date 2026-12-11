# spinach-parser

The fast Rust parser for the [Spinach](https://github.com/spinachlang/spinachlang) language.

It is a LALR parser written in [LALRPOP](https://lalrpop.github.io/lalrpop/) with a small
hand-written contextual lexer (`src/lexer.rs`), exposed to Python through [pyo3](https://pyo3.rs/)
as the `spinach_parser` module:

```python
import spinach_parser, json

statements = json.loads(spinach_parser.parse("bell : H | CX(1)\n0 -> bell | bell <-\n"))
```

`parse(code)` returns the program as a JSON array of statements; syntax and validation
errors raise `ValueError` with a `line L, col C: ...` message.

`spinachlang` uses it as a hard dependency (the source lives in this repo under
`spinach-parser/`); the old pure-Python Lark parser was removed. Both produced identical ASTs.

Since 0.3.1, declaration and import statements also carry a `span: [start, end]` field
(byte offsets of the declared name in the source), which the spinachlang LSP server uses
for go-to-definition, references, rename and the document outline.

## Build

```bash
uv pip install maturin
maturin build --release   # wheel lands in target/wheels/
```

Requires a Rust toolchain (`rustup`) and Python >= 3.10 (abi3 wheel).

Also supported: parameterized pipelines (`rot(t) : RZ(t)` called as `q 0 -> rot(0.25)`),
quantum control (`q 1 -> X ~ q 0`), rich classical conditions
(`q -> X if bits == 3 and not b0`), basis measurement (`MX`/`MY`/`MZ`) and state
preparation (`qs -> PREP([0.5, 0.5, 0.5, 0.5])`). See the spinachlang docs for details.
