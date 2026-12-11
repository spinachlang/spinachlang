""" "types used to describe the language structure"""

from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, Field
from pytket import Qubit, Bit


class QubitDeclaration(BaseModel):
    """Association of a qubit number to a name"""

    name: str
    qubit: Qubit
    span: Optional[List[int]] = None

    # pylint: disable=too-few-public-methods
    class Config:
        """class config"""

        arbitrary_types_allowed = True


class BitDeclaration(BaseModel):
    """Association of a qubit number to a name"""

    name: str
    bit: Bit
    span: Optional[List[int]] = None

    # pylint: disable=too-few-public-methods
    class Config:
        """class config"""

        arbitrary_types_allowed = True


class ListDeclaration(BaseModel):
    """Association of a list to a name"""

    name: str
    items: List[Any]
    span: Optional[List[int]] = None


class GatePipeByName(BaseModel):
    """Call of a pipeline using its name"""

    name: str
    rev: bool


class GateCall(BaseModel):
    """Call of a gate with it's arguments"""

    name: str
    args: List[Any] = Field(default_factory=list)


class PipelineCall(BaseModel):
    """Call of a parameterized pipeline: name(arg, ...) [<-]"""

    name: str
    args: List[Any] = Field(default_factory=list)
    rev: bool = False


class PartGroup(BaseModel):
    """A parenthesized sub-pipeline: (H | X)"""

    parts: List["PartUnion"] = Field(default_factory=list)


class ControlledPart(BaseModel):
    """A part with quantum control qubits: inner ~ ctrl"""

    inner: "PartUnion"
    controls: List[Any] = Field(default_factory=list)


PartUnion = Union[GateCall, GatePipeByName, PipelineCall, PartGroup, ControlledPart]


class GatePipeline(BaseModel):
    """The representation of a pipeline"""

    parts: List[PartUnion]
    scope: Optional[Dict[str, Any]] = None
    params: List[str] = Field(default_factory=list)


class InstructionDeclaration(BaseModel):
    """Association of a gate pipe to a name"""

    name: str
    pipeline: GatePipeline
    span: Optional[List[int]] = None


class Action(BaseModel):
    """Execution of a gatepipe on a qubit"""

    target: Union[str, int, list]
    count: Optional[int] = None
    instruction: Union[GatePipeline, str]


class Import(BaseModel):
    """import a.b.c [as name] — binds a module namespace"""

    module: str
    alias: Optional[str] = None
    span: Optional[List[int]] = None


class FromImport(BaseModel):
    """from a.b import x [as y], z  /  from a.b import * — binds exported names directly"""

    module: str
    items: List[Tuple[str, Optional[str]]] = Field(default_factory=list)
    star: bool = False
    span: Optional[List[int]] = None


class Export(BaseModel):
    """export : [name, ...]  /  export : * — the public names of a library file"""

    names: List[str] = Field(default_factory=list)
    star: bool = False


class BitCond(BaseModel):
    """if <bit>  — fires when the bit is 1"""

    name: str


class CompareCond(BaseModel):
    """if <name> <op> <value> — compare a bit or a bit-list (as little-endian int)"""

    name: str
    op: str
    value: Union[int, float]


class NotCond(BaseModel):
    """if not <cond>"""

    cond: "CondUnion"


class AndCond(BaseModel):
    """if <cond> and <cond> ..."""

    conds: List["CondUnion"]


class OrCond(BaseModel):
    """if <cond> or <cond> ..."""

    conds: List["CondUnion"]


CondUnion = Union[BitCond, CompareCond, NotCond, AndCond, OrCond]


class ConditionalAction(BaseModel):
    """A gate pipeline applied conditionally on a classical condition.

    Maps to TKET's Conditional optype:
      if_pipeline  fires when the condition is true
      else_pipeline fires when it is false (omit for if-only form)
    """

    target: Union[str, int, list]
    condition: CondUnion
    if_pipeline: GatePipeline
    else_pipeline: Optional[GatePipeline] = None


PartGroup.model_rebuild()
ControlledPart.model_rebuild()
NotCond.model_rebuild()
AndCond.model_rebuild()
OrCond.model_rebuild()
GatePipeline.model_rebuild()
