""" "types used to describe the language structure"""

from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, Field
from pytket import Qubit, Bit


class QubitDeclaration(BaseModel):
    """Association of a qubit number to a name"""

    name: str
    qubit: Qubit

    # pylint: disable=too-few-public-methods
    class Config:
        """class config"""

        arbitrary_types_allowed = True


class BitDeclaration(BaseModel):
    """Association of a qubit number to a name"""

    name: str
    bit: Bit

    # pylint: disable=too-few-public-methods
    class Config:
        """class config"""

        arbitrary_types_allowed = True


class ListDeclaration(BaseModel):
    """Association of a list to a name"""

    name: str
    items: List[Union[str, int]]


class GatePipeByName(BaseModel):
    """Call of a pipeline using its name"""

    name: str
    rev: bool


class GateCall(BaseModel):
    """Call of a gate with it's arguments"""

    name: str
    args: List[Union[str, int, float]] = Field(default_factory=list)


class GatePipeline(BaseModel):
    """The representation of a pipeline"""

    parts: List[Union[GateCall, GatePipeByName]]
    scope: Optional[Dict[str, Any]] = None


class InstructionDeclaration(BaseModel):
    """Association of a gate pipe to a name"""

    name: str
    pipeline: GatePipeline


class Action(BaseModel):
    """Execution of a gatepipe on a qubit"""

    target: Union[str, int, list]
    count: Optional[int] = None
    instruction: Union[GatePipeline, str]


class Import(BaseModel):
    """import a.b.c [as name] — binds a module namespace"""

    module: str
    alias: Optional[str] = None


class FromImport(BaseModel):
    """from a.b import x [as y], z  /  from a.b import * — binds exported names directly"""

    module: str
    items: List[Tuple[str, Optional[str]]] = Field(default_factory=list)
    star: bool = False


class Export(BaseModel):
    """export : [name, ...]  /  export : * — the public names of a library file"""

    names: List[str] = Field(default_factory=list)
    star: bool = False


class ConditionalAction(BaseModel):
    """A quantum gate pipeline applied conditionally on a classical bit.

    Maps to TKET's Conditional optype:
      if_pipeline  fires when condition_bit == 1
      else_pipeline fires when condition_bit == 0 (omit for if-only form)
    """

    target: Union[str, int, list]
    condition_bit: str  # name that resolves to a BitDeclaration in the index
    if_pipeline: GatePipeline
    else_pipeline: Optional[GatePipeline] = None
