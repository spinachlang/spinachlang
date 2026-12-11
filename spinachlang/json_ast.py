"""Build AST nodes from the JSON emitted by the Rust parser (spinach_parser)."""

from typing import Union

from pytket import Qubit, Bit

from .errors import SpinachError
from .spinach_types import (
    Action,
    AndCond,
    BitCond,
    BitDeclaration,
    CompareCond,
    ConditionalAction,
    ControlledPart,
    Export,
    FromImport,
    GateCall,
    GatePipeByName,
    GatePipeline,
    Import,
    InstructionDeclaration,
    ListDeclaration,
    NotCond,
    OrCond,
    PartGroup,
    PipelineCall,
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
    parts = []
    for part in payload:
        kind = part["type"]
        if kind == "gate":
            parts.append(GateCall(name=part["name"], args=list(part.get("args", []))))
        elif kind == "ref":
            parts.append(GatePipeByName(name=part["name"], rev=part["rev"]))
        elif kind == "call":
            parts.append(
                PipelineCall(
                    name=part["name"],
                    args=list(part.get("args", [])),
                    rev=part.get("rev", False),
                )
            )
        elif kind == "group":
            parts.append(PartGroup(parts=_parts(part["parts"])))
        elif kind == "controlled":
            parts.append(
                ControlledPart(
                    inner=_parts([part["inner"]])[0],
                    controls=list(part["controls"]),
                )
            )
        else:
            raise SpinachError(f"unknown pipeline part type {kind!r} from parser")
    return parts


def _cond(payload) -> object:
    kind = payload["type"]
    if kind == "bit":
        return BitCond(name=payload["name"])
    if kind == "compare":
        return CompareCond(name=payload["name"], op=payload["op"], value=payload["value"])
    if kind == "not":
        return NotCond(cond=_cond(payload["cond"]))
    if kind == "and":
        return AndCond(conds=[_cond(c) for c in payload["conds"]])
    if kind == "or":
        return OrCond(conds=[_cond(c) for c in payload["conds"]])
    raise SpinachError(f"unknown condition type {kind!r} from parser")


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
                    span=stmt.get("span"),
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
                    span=stmt.get("span"),
                )
            )
        elif kind == "list_decl":
            nodes.append(
                ListDeclaration(name=stmt["name"], items=list(stmt["items"]), span=stmt.get("span"))
            )
        elif kind == "instruction_decl":
            nodes.append(
                InstructionDeclaration(
                    name=stmt["name"],
                    pipeline=GatePipeline(
                        parts=_parts(stmt["pipeline"]),
                        params=list(stmt.get("params", [])),
                    ),
                    span=stmt.get("span"),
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
                    condition=_cond(stmt["cond"]),
                    if_pipeline=GatePipeline(parts=_parts(stmt["if_pipeline"])),
                    else_pipeline=(
                        GatePipeline(parts=_parts(else_pipeline))
                        if else_pipeline is not None
                        else None
                    ),
                )
            )
        elif kind == "import":
            nodes.append(
                Import(module=stmt["module"], alias=stmt["alias"], span=stmt.get("span"))
            )
        elif kind == "from_import":
            nodes.append(
                FromImport(
                    module=stmt["module"],
                    items=[tuple(item) for item in stmt["items"]],
                    star=stmt["star"],
                    span=stmt.get("span"),
                )
            )
        elif kind == "export":
            nodes.append(Export(names=list(stmt["names"]), star=stmt["star"]))
        else:
            raise SpinachError(f"unknown statement type {kind!r} from parser")
    return nodes
