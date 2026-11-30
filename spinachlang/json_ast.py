"""Build AST nodes from the JSON emitted by the Rust parser (spinach_parser)."""

from typing import Union

from pytket import Qubit, Bit

from .errors import SpinachError
from .spinach_types import (
    Action,
    BitDeclaration,
    ConditionalAction,
    Export,
    FromImport,
    Import,
    GateCall,
    GatePipeByName,
    GatePipeline,
    InstructionDeclaration,
    ListDeclaration,
    QubitDeclaration,
)


def _index(value: Union[int, float], what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SpinachError(f"{what} must be a non-negative integer, got {value!r}")
    return value


def _count(value: Union[int, float]) -> int:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return _index(value, "repeat count")


def _parts(payload: list) -> list:
    return [
        GateCall(name=part["name"], args=list(part.get("args", [])))
        if part["type"] == "gate"
        else GatePipeByName(name=part["name"], rev=part["rev"])
        for part in payload
    ]


def _target(target):
    return list(target) if isinstance(target, list) else target


def build(payload: list) -> list:
    """Convert the Rust parser's JSON payload into a list of AST nodes."""
    nodes = []
    for stmt in payload:
        kind = stmt["type"]
        if kind == "qubit_decl":
            nodes.append(
                QubitDeclaration(
                    name=stmt["name"],
                    qubit=Qubit(
                        stmt["register"] or "q",
                        _index(stmt["index"], "qubit index"),
                    ),
                )
            )
        elif kind == "bit_decl":
            nodes.append(
                BitDeclaration(
                    name=stmt["name"],
                    bit=Bit(
                        stmt["register"] or "c",
                        _index(stmt["index"], "bit index"),
                    ),
                )
            )
        elif kind == "list_decl":
            nodes.append(ListDeclaration(name=stmt["name"], items=list(stmt["items"])))
        elif kind == "instruction_decl":
            nodes.append(
                InstructionDeclaration(
                    name=stmt["name"],
                    pipeline=GatePipeline(parts=_parts(stmt["pipeline"])),
                )
            )
        elif kind == "action":
            count = stmt.get("count")
            nodes.append(
                Action(
                    target=_target(stmt["target"]),
                    count=_count(count) if count is not None else None,
                    instruction=GatePipeline(parts=_parts(stmt["pipeline"])),
                )
            )
        elif kind == "conditional":
            else_pipeline = stmt.get("else_pipeline")
            nodes.append(
                ConditionalAction(
                    target=_target(stmt["target"]),
                    condition_bit=stmt["bit"],
                    if_pipeline=GatePipeline(parts=_parts(stmt["if_pipeline"])),
                    else_pipeline=(
                        GatePipeline(parts=_parts(else_pipeline))
                        if else_pipeline is not None
                        else None
                    ),
                )
            )
        elif kind == "import":
            nodes.append(Import(module=stmt["module"], alias=stmt["alias"]))
        elif kind == "from_import":
            nodes.append(
                FromImport(
                    module=stmt["module"],
                    items=[tuple(item) for item in stmt["items"]],
                    star=stmt["star"],
                )
            )
        elif kind == "export":
            nodes.append(Export(names=list(stmt["names"]), star=stmt["star"]))
        else:
            raise SpinachError(f"unknown statement type {kind!r} from parser")
    return nodes
