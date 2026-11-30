"""Module resolution and loading for Spinach `import` / `from ... import`.

Search order for module `a.b.c` (mirrors PYTHONPATH):
  1. the directory of the importing file
  2. the current working directory
  3. each colon-separated entry of the SPINACH_PATH environment variable

Each root is probed for `a/b/c.sph` first, then the package form
`a/b/c/__init__.sph`. Modules are parsed once per compilation (cached by
absolute path) and circular imports are rejected.
"""

import os
from pathlib import Path

from .errors import SpinachError
from .parser import parse_statements
from .spinach_types import (
    BitDeclaration,
    Export,
    FromImport,
    GatePipeline,
    Import,
    InstructionDeclaration,
    ListDeclaration,
    QubitDeclaration,
)


class ModuleNamespace:
    """The namespace of an imported .sph file: its declared members plus exports."""

    def __init__(self, name: str, path: str, members: dict, exports):
        self.name = name
        self.path = path
        self.members = members
        self.exports = exports

    def resolve(self, dotted: str):
        """Walk `a.b.c` through nested module namespaces to a member value."""
        current: object = self
        for part in dotted.split("."):
            if not isinstance(current, ModuleNamespace) or part not in current.members:
                raise SpinachError(f"module {self.name!r} has no attribute {dotted!r}")
            current = current.members[part]
        return current

    def exported_names(self) -> list:
        """Names visible to `from module import ...` (all members if no export list)."""
        if self.exports is None:
            return list(self.members)
        return list(self.exports)


_STDLIB_DIR = Path(__file__).resolve().parent / "stdlib"


def search_roots(base_dir) -> list:
    """Directories searched for modules, in order: file dir, cwd, SPINACH_PATH,
    then the bundled standard library (spinachlang/stdlib)."""
    roots = [Path(base_dir), Path.cwd()]
    roots.extend(Path(p) for p in os.environ.get("SPINACH_PATH", "").split(os.pathsep) if p)
    roots.append(_STDLIB_DIR)
    return roots


def resolve_module(module: str, base_dir) -> Path | None:
    """Find the file for module `a.b.c`, or None if not found."""
    parts = module.split(".")
    for root in search_roots(base_dir):
        as_file = root.joinpath(*parts).with_suffix(".sph")
        as_package = root.joinpath(*parts, "__init__.sph")
        if as_file.is_file():
            return as_file
        if as_package.is_file():
            return as_package
    return None


def _register_member(ns: ModuleNamespace, name: str, value) -> None:
    if name in ns.members:
        raise SpinachError(f"module {ns.name!r}: name {name!r} is declared more than once")
    ns.members[name] = value


def _process_into(node, base_dir, cache: dict, stack: list, register) -> None:  # pylint: disable=too-many-arguments,too-many-positional-arguments
    """Process one statement of a module file via the register callback."""
    match node:
        case QubitDeclaration(name=name, qubit=qubit):
            register(name, qubit)
        case BitDeclaration(name=name, bit=bit):
            register(name, bit)
        case ListDeclaration(name=name, items=items):
            register(name, list(items))
        case InstructionDeclaration(name=name, pipeline=pipeline):
            register(name, pipeline)
        case Import():
            top = import_module(node, base_dir, cache, stack)
            register(node.alias or node.module.split(".")[0], top)
        case FromImport():
            from_import_module(node, base_dir, cache, stack, register)


def load_module(module: str, base_dir, cache: dict, stack: list) -> ModuleNamespace:
    """Load (or return cached) module `a.b.c` as a namespace of its declarations."""
    if module in cache:
        return cache[module]
    if module in stack:
        raise SpinachError(f"circular import: {' -> '.join([*stack, module])}")
    path = resolve_module(module, base_dir)
    if path is None:
        searched = ", ".join(str(r) for r in search_roots(base_dir))
        raise SpinachError(f"cannot find module {module!r} (searched: {searched})")
    ns = ModuleNamespace(module, str(path), {}, None)
    stack.append(module)
    try:
        exports = None
        for node in parse_statements(path.read_text(encoding="utf-8")):
            if isinstance(node, Export):
                exports = None if node.star else set(node.names)
            else:
                _process_into(node, path.parent, cache, stack,
                              lambda name, value: _register_member(ns, name, value))
    finally:
        stack.pop()
    if exports is not None:
        missing = exports - set(ns.members)
        if missing:
            raise SpinachError(
                f"module {module!r} exports undeclared name(s): {', '.join(sorted(missing))}"
            )
    ns.exports = exports
    cache[module] = ns
    return ns


def import_module(node: Import, base_dir, cache: dict, stack: list) -> ModuleNamespace:
    """Handle `import a.b.c [as x]`: with an alias, bind the module itself;
    without, bind the top-level package chain (so `a.b.c` works as `a.b.c`)."""
    parts = node.module.split(".")
    ns = load_module(node.module, base_dir, cache, stack)
    if node.alias is not None:
        return ns
    for i in range(len(parts) - 2, -1, -1):
        prefix = ".".join(parts[: i + 1])
        try:
            parent = load_module(prefix, base_dir, cache, stack)
        except SpinachError:
            parent = ModuleNamespace(prefix, "", {}, None)
        _register_member(parent, parts[i + 1], ns)
        ns = parent
    return ns


def from_import_module(node: FromImport, base_dir, cache: dict, stack: list, register) -> None:
    """Handle `from a.b import x [as y], ...` / `*`: bind exported members directly."""
    ns = load_module(node.module, base_dir, cache, stack)
    if node.star:
        for name in ns.exported_names():
            register(name, ns.members[name])
        return
    for name, alias in node.items:
        if ns.exports is not None and name not in ns.exports:
            raise SpinachError(
                f"module {node.module!r} does not export {name!r} "
                f"(exported: {', '.join(ns.exported_names()) or 'nothing'})"
            )
        if name not in ns.members:
            raise SpinachError(f"module {node.module!r} has no attribute {name!r}")
        value = ns.members[name]
        if isinstance(value, GatePipeline) and value.scope is None:
            value = value.model_copy(update={"scope": ns.members})
        register(alias or name, value)
