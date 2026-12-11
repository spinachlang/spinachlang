"""backend of spinach"""
# pylint: disable=too-many-lines
import functools
import json
import math
from collections import ChainMap
import os
import tempfile
from typing import Callable, Optional, Union
import numpy as np
import sympy
from pytket import Circuit, Qubit, Bit
from pytket.circuit import CircBox, QControlBox, StatePreparationBox
from pytket.circuit import logic_exp
from pytket.qasm import circuit_to_qasm_str
from pytket.qasm.qasm import QASMUnsupportedError
from .errors import SpinachError
from .importer import ModuleNamespace, from_import_module, import_module
from .spinach_types import Export, FromImport, Import
from .spinach_types import (
    AndCond,
    BitCond,
    CompareCond,
    ControlledPart,
    GateCall,
    GatePipeByName,
    GatePipeline,
    NotCond,
    OrCond,
    PartGroup,
    PipelineCall,
    QubitDeclaration,
    BitDeclaration,
    InstructionDeclaration,
    ListDeclaration,
    Action,
    ConditionalAction,
)
def _per_target(fn: Callable) -> Callable:
    """Decorator: lift a single-target handler to the uniform multi-target dispatch interface.
    Every function stored in a dispatch table must have the same signature:
        fn(c: Circuit, targets: list, args: list, cond: Optional[dict]) -> None
    Individual gate handlers are simpler to write as single-target:
        fn(c: Circuit, target, args: list, cond: Optional[dict]) -> None
    Applied as ``@_per_target`` (above ``@staticmethod``) on each single-target handler
    at definition time so that the dispatch table entries need no manual wrapping.
    Group handlers (BARRIER, MEASURE) are NOT decorated — they already accept a
    list and decide for themselves how to map targets to TKET calls.
    """
    def wrapped(c: Circuit, targets: list, args: list, cond: Optional[dict] = None) -> None:
        list(map(lambda target: fn(c, target, args, cond), targets))
    wrapped.__doc__ = fn.__doc__
    return wrapped
class Backend:
    """backend of spinach"""
    DEFAULT_QUBIT_REGISTER = "q"
    DEFAULT_BIT_REGISTER = "c"
    # ── Single-target qubit handlers ──────────────────────────────────────
    # Signature: fn(c, target: Qubit, args, cond)
    # Decorated with @_per_target to satisfy the uniform multi-target dispatch interface.
    @_per_target
    @staticmethod
    def __handle_x_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """X gate"""
        c.X(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_y_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """Y gate"""
        c.Y(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_z_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """Z gate"""
        c.Z(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_h_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """H gate"""
        c.H(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_s_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """S gate"""
        c.S(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_t_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """T gate"""
        c.T(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_sdg_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """S dagger gate"""
        c.Sdg(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_tdg_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """T dagger gate"""
        c.Tdg(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_rx_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """RX gate"""
        c.Rx(args[0], target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_ry_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """RY gate"""
        c.Ry(args[0], target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_rz_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """RZ gate"""
        c.Rz(args[0], target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_cx_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """CX gate"""
        controller = Backend.__qubit_arg(c, args[0])
        c.CX(controller, target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_fliped_cx_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """FCX gate"""
        controller = Backend.__qubit_arg(c, args[0])
        c.CX(target, controller, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_cy_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """CY gate"""
        controller = Backend.__qubit_arg(c, args[0])
        c.CY(controller, target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_fliped_cy_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """FCY gate"""
        controller = Backend.__qubit_arg(c, args[0])
        c.CY(target, controller, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_cz_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """CZ gate"""
        controller = Backend.__qubit_arg(c, args[0])
        c.CZ(controller, target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_fliped_cz_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """FCZ gate"""
        controller = Backend.__qubit_arg(c, args[0])
        c.CZ(target, controller, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_ch_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """CH gate"""
        controller = Backend.__qubit_arg(c, args[0])
        c.CH(controller, target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_fliped_ch_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """FCH gate"""
        controller = Backend.__qubit_arg(c, args[0])
        c.CH(target, controller, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_cu1_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """CU1 gate"""
        controller = Backend.__qubit_arg(c, args[1])
        c.CU1(args[0], controller, target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_swap_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """SWAP gate"""
        controller = Backend.__qubit_arg(c, args[0])
        c.SWAP(target, controller, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_ccx_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """CCX gate"""
        c1 = Backend.__qubit_arg(c, args[0])
        c2 = Backend.__qubit_arg(c, args[1])
        Backend.__ensure_qubit(c, c1)
        Backend.__ensure_qubit(c, c2)
        c.CCX(c1, c2, target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_reset_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """Reset gate"""
        c.Reset(target, **(cond or {}))
    # ── New 1-qubit gates ─────────────────────────────────────────────────
    @_per_target
    @staticmethod
    def __handle_sx_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """√X gate"""
        c.SX(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_sxdg_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """√X† gate"""
        c.SXdg(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_v_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """V gate (≡ √X in TKET convention)"""
        c.V(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_vdg_gate(c: Circuit, target: Qubit, _: list, cond: Optional[dict] = None):
        """V† gate"""
        c.Vdg(target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_u1_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """IBM U1(λ) gate — diagonal single-qubit; 1 angle in half-turns."""
        if len(args) != 1:
            raise SpinachError("U1 requires exactly 1 angle argument: U1(λ)")
        c.U1(args[0], target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_u2_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """IBM U2(φ, λ) gate — 2 angles in half-turns."""
        if len(args) != 2:
            raise SpinachError("U2 requires exactly 2 angle arguments: U2(φ, λ)")
        c.U2(args[0], args[1], target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_u3_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """IBM U3(θ, φ, λ) gate — full SU(2); 3 angles in half-turns."""
        if len(args) != 3:
            raise SpinachError("U3 requires exactly 3 angle arguments: U3(θ, φ, λ)")
        c.U3(args[0], args[1], args[2], target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_tk1_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """TKET TK1(α, β, γ) Euler decomposition; 3 angles in half-turns."""
        if len(args) != 3:
            raise SpinachError("TK1 requires exactly 3 angle arguments: TK1(α, β, γ)")
        c.TK1(args[0], args[1], args[2], target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_phasedx_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """PhasedX(exponent, phase) — X rotation around a phase-shifted axis; 2 angles in half-turns."""
        if len(args) < 2:
            raise SpinachError("PX / PHASEDX requires exactly 2 arguments: PX(exponent, phase)")
        c.PhasedX(args[0], args[1], target, **(cond or {}))
    # ── New 2-qubit gates ─────────────────────────────────────────────────
    @_per_target
    @staticmethod
    def __handle_crx_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """Controlled-Rx gate: CRX(angle, ctrl) — 1 angle + control qubit."""
        if len(args) < 2:
            raise SpinachError("CRX requires 2 arguments: CRX(angle, ctrl)")
        ctrl = Backend.__qubit_arg(c, args[1])
        c.CRx(args[0], ctrl, target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_cry_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """Controlled-Ry gate: CRY(angle, ctrl) — 1 angle + control qubit."""
        if len(args) < 2:
            raise SpinachError("CRY requires 2 arguments: CRY(angle, ctrl)")
        ctrl = Backend.__qubit_arg(c, args[1])
        c.CRy(args[0], ctrl, target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_crz_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """Controlled-Rz gate: CRZ(angle, ctrl) — 1 angle + control qubit."""
        if len(args) < 2:
            raise SpinachError("CRZ requires 2 arguments: CRZ(angle, ctrl)")
        ctrl = Backend.__qubit_arg(c, args[1])
        c.CRz(args[0], ctrl, target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_ecr_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """Echoed Cross-Resonance gate: ECR(ctrl)."""
        if len(args) < 1:
            raise SpinachError("ECR requires 1 argument: ECR(ctrl)")
        ctrl = Backend.__qubit_arg(c, args[0])
        c.ECR(ctrl, target, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_iswap_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """iSWAP gate: ISWAP(angle, other) — angle in half-turns."""
        if len(args) < 2:
            raise SpinachError("ISWAP requires 2 arguments: ISWAP(angle, other)")
        other = Backend.__qubit_arg(c, args[1])
        c.ISWAP(args[0], target, other, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_iswapmax_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """Maximal iSWAP gate (≡ ISWAP(1)): ISWAPMAX(other)."""
        if len(args) < 1:
            raise SpinachError("ISWAPMAX requires 1 argument: ISWAPMAX(other)")
        other = Backend.__qubit_arg(c, args[0])
        c.ISWAPMax(target, other, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_zzmax_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """ZZMax gate (≡ ZZPhase(½)): ZZMAX(other)."""
        if len(args) < 1:
            raise SpinachError("ZZMAX requires 1 argument: ZZMAX(other)")
        other = Backend.__qubit_arg(c, args[0])
        c.ZZMax(target, other, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_zzphase_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """ZZPhase(angle, other) — e^{-i·angle·π/2 ZZ}; angle in half-turns."""
        if len(args) < 2:
            raise SpinachError("ZZPH requires 2 arguments: ZZPH(angle, other)")
        other = Backend.__qubit_arg(c, args[1])
        c.ZZPhase(args[0], target, other, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_xxphase_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """XXPhase(angle, other) — e^{-i·angle·π/2 XX}; angle in half-turns."""
        if len(args) < 2:
            raise SpinachError("XXPH requires 2 arguments: XXPH(angle, other)")
        other = Backend.__qubit_arg(c, args[1])
        c.XXPhase(args[0], target, other, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_yyphase_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """YYPhase(angle, other) — e^{-i·angle·π/2 YY}; angle in half-turns."""
        if len(args) < 2:
            raise SpinachError("YYPH requires 2 arguments: YYPH(angle, other)")
        other = Backend.__qubit_arg(c, args[1])
        c.YYPhase(args[0], target, other, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_fsim_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """Fermionic Simulation gate: FSIM(θ, φ, other) — 2 angles + partner qubit."""
        if len(args) < 3:
            raise SpinachError("FSIM requires 3 arguments: FSIM(θ, φ, other)")
        other = Backend.__qubit_arg(c, args[2])
        c.FSim(args[0], args[1], target, other, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_tk2_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """TKET TK2(a, b, c, other) — canonical 2-qubit interaction; 3 angles + partner qubit."""
        if len(args) < 4:
            raise SpinachError("TK2 requires 4 arguments: TK2(a, b, c, other)")
        other = Backend.__qubit_arg(c, args[3])
        c.TK2(args[0], args[1], args[2], target, other, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_phiswap_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """PhasedISWAP gate: PHISWAP(p, t, other) — 2 angles + partner qubit."""
        if len(args) < 3:
            raise SpinachError("PHISWAP requires 3 arguments: PHISWAP(p, t, other)")
        other = Backend.__qubit_arg(c, args[2])
        c.PhasedISWAP(args[0], args[1], target, other, **(cond or {}))
    # ── New 3-qubit gates ─────────────────────────────────────────────────
    @_per_target
    @staticmethod
    def __handle_cswap_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """CSWAP / Fredkin gate: CSWAP(ctrl, other) — swaps target↔other when ctrl=|1⟩."""
        if len(args) < 2:
            raise SpinachError("CSWAP / FREDKIN requires 2 arguments: CSWAP(ctrl, other)")
        ctrl = Backend.__qubit_arg(c, args[0])
        other = Backend.__qubit_arg(c, args[1])
        Backend.__ensure_qubit(c, ctrl)
        Backend.__ensure_qubit(c, other)
        c.CSWAP(ctrl, target, other, **(cond or {}))
    @_per_target
    @staticmethod
    def __handle_xxphase3_gate(c: Circuit, target: Qubit, args: list, cond: Optional[dict] = None):
        """3-qubit XXPhase3(angle, q1, q2) — simultaneous XX interactions on all pairs."""
        if len(args) < 3:
            raise SpinachError("XXP3 requires 3 arguments: XXP3(angle, q1, q2)")
        q1 = Backend.__qubit_arg(c, args[1])
        q2 = Backend.__qubit_arg(c, args[2])
        Backend.__ensure_qubit(c, q1)
        Backend.__ensure_qubit(c, q2)
        c.XXPhase3(args[0], target, q1, q2, **(cond or {}))
    # ── New group handlers ────────────────────────────────────────────────
    @staticmethod
    def __handle_phase_group(c: Circuit, _targets: list, args: list, cond: Optional[dict] = None):
        """PHASE(angle) — adds a global phase of angle × π to the whole circuit.
        The target qubit is accepted for syntactic consistency but is ignored:
        global phase is a scalar property of the circuit, not tied to any qubit.
        Raises if used inside a classical conditional branch (not meaningful there).
        """
        if not args:
            raise SpinachError("PHASE requires one angle argument in half-turns: PHASE(angle)")
        if cond:
            raise SpinachError(
                "PHASE (global phase) cannot be used inside a conditional branch — "
                "global phase has no physical observable effect when conditioned."
            )
        c.add_phase(args[0])
    @staticmethod
    def __handle_circbox_group(c: Circuit, targets: list, args: list, cond: Optional[dict] = None):
        """CIRCBOX(instruction) — compiles a named instruction pipeline into a CircBox sub-circuit.
        Usage:  [q0, q1] -> CIRCBOX(bell_prep)
        The named instruction is compiled into a fresh n-qubit sub-circuit
        (where n = number of qubit targets) with abstract qubits q[0]..q[n-1].
        Integer qubit references inside the pipeline (e.g. CX(1)) map directly
        to the corresponding abstract qubit in the box.  The targets supplied
        here define how those abstract qubits map back to the parent circuit.
        Limitations:
          - Named qubit references from the parent scope inside the pipeline
            are not remapped; they must not exceed the sub-circuit qubit count.
          - Conditional CIRCBOX is not supported.
        """
        if not args:
            raise SpinachError(
                "CIRCBOX requires one argument: the name of a declared instruction pipeline. "
                "Example:  [q0, q1] -> CIRCBOX(bell_prep)"
            )
        pipeline = args[0]
        if not isinstance(pipeline, GatePipeline):
            raise SpinachError(
                f"CIRCBOX argument must resolve to a named instruction pipeline, "
                f"got {type(pipeline).__name__}. "
                "Declare it first as 'name : gate | pipeline'."
            )
        if cond:
            raise SpinachError("CIRCBOX cannot be used inside a conditional branch.")
        qubit_targets = [t for t in targets if isinstance(t, Qubit)]
        n_qubits = len(qubit_targets)
        if n_qubits < 1:
            raise SpinachError("CIRCBOX requires at least one qubit target.")
        # Build a fresh sub-circuit with abstract qubits q[0]..q[n_qubits-1].
        sub = Circuit(n_qubits)
        sub_index: dict = {i: Qubit(Backend.DEFAULT_QUBIT_REGISTER, i) for i in range(n_qubits)}
        # Compile the pipeline into the sub-circuit targeting sub qubit 0.
        # Integer args such as CX(1) reference sub qubit 1, which maps to
        # targets[1] in the parent circuit via add_circbox ordering.
        first_sub_qubit = Qubit(Backend.DEFAULT_QUBIT_REGISTER, 0)
        Backend.__execute_pipeline_for_targets([first_sub_qubit], pipeline, sub, sub_index)
        box = CircBox(sub)
        list(map(lambda q: Backend.__ensure_qubit(c, q), qubit_targets))
        c.add_circbox(box, qubit_targets)
    # ── Group qubit handlers ───────────────────────────────────────────────
    # Signature: fn(c, targets: list[Qubit], args, cond)
    # Stored directly in the dispatch table (no _per_target wrapping needed).
    @staticmethod
    def __handle_barrier_group(c: Circuit, targets: list, _args: list, cond: Optional[dict] = None):
        """BARRIER — one joint barrier across all qubit targets.
        A single c.add_barrier([q0, q1, ...]) is a cross-qubit synchronisation
        point; N separate single-qubit calls would not carry the same guarantee.
        """
        if cond:
            raise SpinachError("BARRIER cannot be used inside a conditional (if/else) branch.")
        qubit_list = [t for t in targets if isinstance(t, Qubit)]
        if qubit_list:
            c.add_barrier(qubit_list)
    @staticmethod
    def __handle_measure_group(c: Circuit, targets: list, args: list, cond: Optional[dict] = None):
        """MEASURE applied to a group of qubits.
        Uses c.measure_all() when every circuit qubit is targeted with no
        explicit destination bit and no condition (the `* -> M` case).
        Falls back to individual Measure gates otherwise.
        """
        qubit_targets = [t for t in targets if isinstance(t, Qubit)]
        if not qubit_targets:
            return
        if not args and not cond and set(qubit_targets) == set(c.qubits):
            c.measure_all()
            return
        def _measure_qubit(qubit: Qubit) -> None:
            bit = args[0] if (args and isinstance(args[0], Bit)) else Bit(Backend.DEFAULT_BIT_REGISTER, qubit.index[0])
            Backend.__ensure_bit(c, bit)
            c.Measure(qubit, bit, **(cond or {}))
        list(map(_measure_qubit, qubit_targets))
    @_per_target
    @staticmethod
    def __handle_not_bit(c: Circuit, target: Bit, args: list, _cond: Optional[dict] = None):
        """Classical NOT: target = NOT source  (source defaults to target for in-place)"""
        if len(args) > 1:
            raise SpinachError("NOT takes 0 or 1 argument: NOT  or  NOT(src_bit)")
        src = args[0] if args else target
        if not isinstance(src, Bit):
            raise SpinachError(f"NOT source must be a classical Bit, got {type(src).__name__}")
        Backend.__ensure_bit(c, src)
        Backend.__ensure_bit(c, target)
        c.add_c_not(src, target)
    @_per_target
    @staticmethod
    def __handle_set_bit(c: Circuit, target: Bit, args: list, _cond: Optional[dict] = None):
        """Classical SET: target = 0 or 1"""
        if len(args) != 1 or not isinstance(args[0], int):
            raise SpinachError("SET requires exactly one integer literal: SET(0) or SET(1)")
        if args[0] not in (0, 1):
            raise SpinachError(f"SET argument must be 0 or 1, got {args[0]}")
        Backend.__ensure_bit(c, target)
        c.add_c_setbits([bool(args[0])], [target])
    @_per_target
    @staticmethod
    def __handle_and_bit(c: Circuit, target: Bit, args: list, _cond: Optional[dict] = None):
        """Classical AND: target = args[0] AND args[1]"""
        if len(args) != 2 or not all(isinstance(a, Bit) for a in args):
            raise SpinachError("AND requires exactly 2 bit arguments: AND(b0, b1)")
        b0, b1 = args
        list(map(lambda b: Backend.__ensure_bit(c, b), [b0, b1, target]))
        c.add_c_and(b0, b1, target)
    @_per_target
    @staticmethod
    def __handle_or_bit(c: Circuit, target: Bit, args: list, _cond: Optional[dict] = None):
        """Classical OR: target = args[0] OR args[1]"""
        if len(args) != 2 or not all(isinstance(a, Bit) for a in args):
            raise SpinachError("OR requires exactly 2 bit arguments: OR(b0, b1)")
        b0, b1 = args
        list(map(lambda b: Backend.__ensure_bit(c, b), [b0, b1, target]))
        c.add_c_or(b0, b1, target)
    @_per_target
    @staticmethod
    def __handle_xor_bit(c: Circuit, target: Bit, args: list, _cond: Optional[dict] = None):
        """Classical XOR: target = args[0] XOR args[1]"""
        if len(args) != 2 or not all(isinstance(a, Bit) for a in args):
            raise SpinachError("XOR requires exactly 2 bit arguments: XOR(b0, b1)")
        b0, b1 = args
        list(map(lambda b: Backend.__ensure_bit(c, b), [b0, b1, target]))
        c.add_c_xor(b0, b1, target)
    @_per_target
    @staticmethod
    def __handle_copy_bit(c: Circuit, target: Bit, args: list, _cond: Optional[dict] = None):
        """Classical COPY: target = args[0]"""
        if len(args) != 1 or not isinstance(args[0], Bit):
            raise SpinachError("COPY requires exactly 1 bit argument: COPY(src_bit)")
        src = args[0]
        Backend.__ensure_bit(c, src)
        Backend.__ensure_bit(c, target)
        c.add_c_copybits([src], [target])
    # ── Basis measurement (MX / MY / MZ) and state preparation (PREP) ──
    @staticmethod
    def __handle_measure_basis(c: Circuit, targets: list, args: list, basis: str, cond: Optional[dict] = None):
        """Measure in the X / Y / Z basis: rotate into the Z basis, then Measure.
        MX = H then M;  MY = Sdg then H then M;  MZ = M."""
        def _measure(qubit: Qubit) -> None:
            if basis == "X":
                c.H(qubit)
            elif basis == "Y":
                c.Sdg(qubit)
                c.H(qubit)
            bit = args[0] if (args and isinstance(args[0], Bit)) else Bit(Backend.DEFAULT_BIT_REGISTER, qubit.index[0])
            Backend.__ensure_bit(c, bit)
            c.Measure(qubit, bit, **(cond or {}))
        list(map(_measure, [t for t in targets if isinstance(t, Qubit)]))
    @staticmethod
    def __handle_mx(c: Circuit, targets: list, args: list, cond: Optional[dict] = None):
        """Measure in the X basis"""
        Backend.__handle_measure_basis(c, targets, args, "X", cond)
    @staticmethod
    def __handle_my(c: Circuit, targets: list, args: list, cond: Optional[dict] = None):
        """Measure in the Y basis"""
        Backend.__handle_measure_basis(c, targets, args, "Y", cond)
    @staticmethod
    def __handle_mz(c: Circuit, targets: list, args: list, cond: Optional[dict] = None):
        """Measure in the Z basis (same as M)"""
        Backend.__handle_measure_basis(c, targets, args, "Z", cond)
    @staticmethod
    def __handle_prep(c: Circuit, targets: list, args: list, cond: Optional[dict] = None):
        """PREP([a0, ..., a_{2^n - 1}]) -> qubits — prepare a state from amplitudes.
        Amplitudes are auto-normalized; the first target qubit is the MOST
        significant bit of the amplitude index (matching pytket statevector order)."""
        if cond:
            raise SpinachError("PREP cannot be used inside a conditional (if/else) branch.")
        if len(args) != 1 or not isinstance(args[0], list):
            raise SpinachError(
                "PREP requires exactly one amplitude list: PREP([a0, a1, ...]) -> qubits"
            )
        raw = args[0]
        if any(isinstance(a, (bool, str, sympy.Symbol)) for a in raw):
            raise SpinachError("PREP amplitudes must be numbers, got a name or symbol")
        amps = [float(a) for a in raw]
        qubit_targets = [t for t in targets if isinstance(t, Qubit)]
        n = len(qubit_targets)
        if n == 0:
            raise SpinachError("PREP requires at least one qubit target.")
        if len(amps) != 2 ** n:
            raise SpinachError(
                f"PREP needs exactly 2^{n} = {2 ** n} amplitudes for {n} qubit(s), got {len(amps)}"
            )
        norm = math.sqrt(sum(a * a for a in amps))
        if norm == 0:
            raise SpinachError("PREP amplitudes must not all be zero")
        vec = np.array([a / norm for a in amps], dtype=complex)
        list(map(lambda q: Backend.__ensure_qubit(c, q), qubit_targets))
        c.add_state_preparation_box(StatePreparationBox(vec), qubit_targets)
    __qubit_dispatch: dict = {
        # ── Single-qubit ──────────────────────────────────────────────
        "N":        __handle_x_gate,
        "X":        __handle_x_gate,
        "Y":        __handle_y_gate,
        "Z":        __handle_z_gate,
        "H":        __handle_h_gate,
        "S":        __handle_s_gate,
        "ST":       __handle_sdg_gate,
        "TT":       __handle_tdg_gate,
        "T":        __handle_t_gate,
        "RX":       __handle_rx_gate,
        "RY":       __handle_ry_gate,
        "RZ":       __handle_rz_gate,
        # √X family
        "SX":       __handle_sx_gate,
        "SXDG":     __handle_sxdg_gate,
        "V":        __handle_v_gate,
        "VDG":      __handle_vdg_gate,
        # IBM universal gates
        "U1":       __handle_u1_gate,
        "U2":       __handle_u2_gate,
        "U3":       __handle_u3_gate,
        # TKET native
        "TK1":      __handle_tk1_gate,
        # Phased gates
        "PX":       __handle_phasedx_gate,
        "PHASEDX":  __handle_phasedx_gate,
        # ── Two-qubit ─────────────────────────────────────────────────
        "CX":       __handle_cx_gate,
        "CNOT":     __handle_cx_gate,
        "FCX":      __handle_fliped_cx_gate,
        "FCNOT":    __handle_fliped_cx_gate,
        "CY":       __handle_cy_gate,
        "FCY":      __handle_fliped_cy_gate,
        "CZ":       __handle_cz_gate,
        "FCZ":      __handle_fliped_cz_gate,
        "CH":       __handle_ch_gate,
        "FCH":      __handle_fliped_ch_gate,
        "CU1":      __handle_cu1_gate,
        "SWAP":     __handle_swap_gate,
        # Controlled-rotation family
        "CRX":      __handle_crx_gate,
        "CRY":      __handle_cry_gate,
        "CRZ":      __handle_crz_gate,
        # Cross-resonance
        "ECR":      __handle_ecr_gate,
        # iSWAP family
        "ISWAP":    __handle_iswap_gate,
        "ISWAPMAX": __handle_iswapmax_gate,
        # ZZ / XX / YY interaction family
        "ZZMAX":    __handle_zzmax_gate,
        "ZZPH":     __handle_zzphase_gate,
        "XXPH":     __handle_xxphase_gate,
        "YYPH":     __handle_yyphase_gate,
        # Parametric 2-qubit
        "FSIM":     __handle_fsim_gate,
        "TK2":      __handle_tk2_gate,
        "PHISWAP":  __handle_phiswap_gate,
        # ── Three-qubit ───────────────────────────────────────────────
        "CCX":      __handle_ccx_gate,
        "TOFFOLI":  __handle_ccx_gate,
        "CSWAP":    __handle_cswap_gate,
        "FREDKIN":  __handle_cswap_gate,
        "XXP3":     __handle_xxphase3_gate,
        # ── Lifecycle ─────────────────────────────────────────────────
        "R":        __handle_reset_gate,
        "RESET":    __handle_reset_gate,
        # ── Group (already list-based, no _per_target wrapping) ───────
        "M":        __handle_measure_group,
        "MEASURE":  __handle_measure_group,
        "MX":       __handle_mx,
        "MY":       __handle_my,
        "MZ":       __handle_mz,
        "BARRIER":  __handle_barrier_group,
        "PHASE":    __handle_phase_group,
        "CIRCBOX":  __handle_circbox_group,
        "PREP":     __handle_prep,
    }
    __bit_dispatch: dict = {
        "NOT":  __handle_not_bit,
        "SET":  __handle_set_bit,
        "AND":  __handle_and_bit,
        "OR":   __handle_or_bit,
        "XOR":  __handle_xor_bit,
        "COPY": __handle_copy_bit,
    }
    # ── Circuit utilities ──
    @staticmethod
    def __ensure_qubit(c: Circuit, qb: Union[int, Qubit]):
        """Ensure the qubit is in the circuit."""
        q = Qubit(Backend.DEFAULT_QUBIT_REGISTER, qb) if isinstance(qb, int) else qb
        if q not in c.qubits:
            c.add_qubit(q)
            Backend.__ensure_bit(c, Bit(Backend.DEFAULT_BIT_REGISTER, q.index[0]))

    @staticmethod
    def __ensure_bit(c: Circuit, b: Union[int, Bit]):
        """Ensure the bit is in the circuit."""
        bit = Bit(Backend.DEFAULT_BIT_REGISTER, b) if isinstance(b, int) else b
        if bit not in c.bits:
            c.add_bit(bit)

    @staticmethod
    def __qubit_arg(c: Circuit, arg) -> Qubit:
        """Resolve a gate argument to a Qubit and ensure it exists in the circuit."""
        match arg:
            case Qubit():
                Backend.__ensure_qubit(c, arg)
                return arg
            case bool():
                raise SpinachError(f"expected a qubit (index or qubit name), got {arg!r}")
            case int() if arg >= 0:
                q = Qubit(Backend.DEFAULT_QUBIT_REGISTER, arg)
                Backend.__ensure_qubit(c, q)
                return q
            case sympy.Symbol():
                raise SpinachError(
                    f"unknown name {arg.name!r} — it is not declared. Symbolic names are only "
                    "valid as gate angles (e.g. RZ(theta))"
                )
            case _:
                raise SpinachError(f"expected a qubit (index or qubit name), got {arg!r}")

    @staticmethod
    def __symbol_table(index: dict) -> dict:
        """The shared {name: sympy.Symbol} table for symbolic gate angles."""
        maps = index.maps if isinstance(index, ChainMap) else [index]
        for m in maps:
            if Backend._SYMBOLS_KEY in m:
                return m[Backend._SYMBOLS_KEY]
        return {}

    @staticmethod
    def __symbol(index: dict, name: str):
        """Return (creating if needed) the sympy Symbol for an undeclared arg name."""
        table = Backend.__symbol_table(index)
        if name not in table:
            table[name] = sympy.Symbol(name)
        return table[name]

    # ── Adjoints (for the reverse operator `<-`, which is the unitary inverse) ──
    _SELF_ADJOINT_GATES = frozenset({
        "X", "N", "Y", "Z", "H", "NOT", "BARRIER",
        "CX", "CNOT", "FCX", "FCNOT", "CY", "FCY", "CZ", "FCZ", "CH", "FCH",
        "SWAP", "CCX", "TOFFOLI", "CSWAP", "FREDKIN",
        "ISWAPMAX", "ZZMAX", "ECR",
    })
    _ADJOINT_NAMES = {"S": "ST", "ST": "S", "T": "TT", "TT": "T", "SX": "SXDG", "SXDG": "SX", "V": "VDG", "VDG": "V"}
    _ADJOINT_NEGATE = {
        "RX": None, "RY": None, "RZ": None, "U1": None, "PHASE": None,
        "CU1": {0}, "CRX": {0}, "CRY": {0}, "CRZ": {0},
        "ZZPH": {0}, "XXPH": {0}, "YYPH": {0}, "ISWAP": {0}, "XXP3": {0},
        "FSIM": {0, 1}, "TK2": {0, 1, 2}, "PHISWAP": {1}, "PX": {0}, "PHASEDX": {0},
    }
    _NON_REVERSIBLE = frozenset({
        "M", "MEASURE", "MX", "MY", "MZ", "RESET", "R", "SET", "AND", "OR", "XOR", "COPY", "CIRCBOX",
    })
    # gate signatures for the explicit full-argument form G(a1, ..., ak):
    # name -> (n_angle_args, n_qubit_args, flipped). With all qubit args given,
    # the last qubit arg is the target (first for flipped F-gates) and the
    # remaining args feed the handler as usual. Otherwise the action target
    # is used (legacy form). Gates not listed here never use the full form.
    _GATE_SIG = {
        **{g: (0, 1, False) for g in ("X", "N", "Y", "Z", "H", "S", "ST", "T", "TT", "SX", "SXDG", "V", "VDG")},
        "RX": (1, 1, False), "RY": (1, 1, False), "RZ": (1, 1, False), "U1": (1, 1, False),
        "U2": (2, 1, False), "U3": (3, 1, False), "TK1": (3, 1, False),
        "PX": (2, 1, False), "PHASEDX": (2, 1, False),
        **{g: (0, 2, False) for g in ("CX", "CNOT", "CY", "CZ", "CH", "SWAP", "ECR", "ISWAPMAX", "ZZMAX")},
        **{g: (0, 2, True) for g in ("FCX", "FCNOT", "FCY", "FCZ", "FCH")},
        "CU1": (1, 2, False), "CRX": (1, 2, False), "CRY": (1, 2, False), "CRZ": (1, 2, False),
        "ISWAP": (1, 2, False), "ZZPH": (1, 2, False), "XXPH": (1, 2, False), "YYPH": (1, 2, False),
        "FSIM": (2, 2, False), "PHISWAP": (2, 2, False), "TK2": (3, 2, False),
        "CCX": (0, 3, False), "TOFFOLI": (0, 3, False), "CSWAP": (0, 3, False), "FREDKIN": (0, 3, False),
        "XXP3": (1, 3, False),
    }
    _SYMBOLS_KEY = "__symbols__"

    @staticmethod
    def _full_form(name, number_args):
        """Resolve the explicit-qubits form (CX(a, b), H(b), CCX(a, b, c), ...):
        the last qubit argument is the target (the first for flipped gates).
        Returns (target_qubits, remaining_args), or None when the form does not apply."""
        sig = Backend._GATE_SIG.get(name)
        if sig is None:
            return None
        n_ang, n_q, flip = sig
        qubit_args = number_args[n_ang:]

        def qubit_like(a):
            return isinstance(a, Qubit) or (
                isinstance(a, int) and not isinstance(a, bool) and a >= 0
            )

        if len(number_args) == n_ang + n_q and all(map(qubit_like, qubit_args)):
            qubits = [
                a if isinstance(a, Qubit) else Qubit(Backend.DEFAULT_QUBIT_REGISTER, a)
                for a in qubit_args
            ]
            if flip:
                return [qubits[0]], number_args[:n_ang] + qubits[1:]
            return [qubits[-1]], number_args[:n_ang] + qubits[:-1]
        return None

    @staticmethod
    def __adjoint_gate_call(part: GateCall) -> GateCall:
        """Return the adjoint (dagger) of a gate call."""
        name = part.name
        if name in Backend._NON_REVERSIBLE:
            raise SpinachError(
                f"'{name}' is not reversible and cannot appear in a reversed (<-) pipeline"
            )
        if name == "PREP":
            raise SpinachError(
                "PREP is a state preparation, not a self-adjoint gate — its inverse is not "
                "expressible as PREP, so it cannot appear in a reversed (<-) pipeline"
            )
        if name in Backend._SELF_ADJOINT_GATES:
            return part
        if name in Backend._ADJOINT_NAMES:
            return GateCall(name=Backend._ADJOINT_NAMES[name], args=list(part.args))

        def _negated(args, positions=None):
            return [
                -a if (positions is None or i in positions) and isinstance(a, (int, float)) else a
                for i, a in enumerate(args)
            ]

        if name in Backend._ADJOINT_NEGATE:
            return GateCall(name=name, args=_negated(part.args, Backend._ADJOINT_NEGATE[name]))
        if name == "TK1":
            return GateCall(name=name, args=_negated(part.args)[::-1])
        if name == "U2":
            return GateCall(name="U3", args=[-0.5, -part.args[1], -part.args[0]])
        if name == "U3":
            return GateCall(name=name, args=[-part.args[0], -part.args[2], -part.args[1]])
        raise SpinachError(f"no adjoint is defined for gate {name!r}")

    @staticmethod
    def __lookup_scoped(index: dict, ref: str):
        """Resolve a (possibly dotted, module.attr) reference.

        Returns (value, scope): scope is the index to use for names appearing
        inside the resolved value — a ChainMap of the module's members over
        the current index when the value comes from a module, else the index.
        """
        if "." not in ref:
            return (index[ref] if ref in index else None), index
        head, rest = ref.split(".", 1)
        if head not in index:
            return None, index
        module = index[head]
        if not isinstance(module, ModuleNamespace):
            raise SpinachError(f"{head!r} is not a module, so {ref!r} cannot be resolved")
        try:
            value = module.resolve(rest)
        except SpinachError:
            return None, index
        scope = ChainMap(module.members, index) if isinstance(module, ModuleNamespace) else index
        if ref.count(".") > 0 and rest.count(".") > 0:
            head2 = rest.split(".", 1)[0]
            sub = module.members.get(head2)
            if isinstance(sub, ModuleNamespace):
                scope = ChainMap(sub.members, ChainMap(module.members, index))
        return value, scope

    @staticmethod
    def __lookup(index: dict, ref: str):
        """Resolve a (possibly dotted, module.attr) name reference to its value."""
        return Backend.__lookup_scoped(index, ref)[0]

    # ── Pipeline execution engine ──
    @staticmethod
    def __execute_pipeline_for_targets(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-branches,too-many-statements
        targets: list,
        pipeline: GatePipeline,
        c: Circuit,
        index: dict,
        cond: Optional[dict] = None,
        seen: frozenset = frozenset(),
        dagger: bool = False,
    ):
        """Execute a gate pipeline against a resolved list of targets.

        With dagger=True the pipeline runs as its adjoint: parts are applied
        in reverse order, each gate replaced by its inverse. `seen` tracks
        named-instruction expansion to reject cyclic references.
        """
        parts = pipeline.parts[::-1] if dagger else pipeline.parts

        def _resolve_arg(x, gate_name):
            if not isinstance(x, str):
                return x
            value = Backend.__lookup(index, x)
            if value is None:
                # undeclared name in a gate argument: a symbolic parameter (angle)
                return Backend.__symbol(index, x)
            if isinstance(value, list) and gate_name not in ("CIRCBOX", "PREP"):
                raise SpinachError(
                    f"name {x!r} is not a qubit, bit or number, so it cannot be an argument of {gate_name!r}"
                )
            if isinstance(value, GatePipeline) and gate_name != "CIRCBOX":
                raise SpinachError(
                    f"name {x!r} is an instruction, not a qubit, bit or number, "
                    f"so it cannot be an argument of {gate_name!r}"
                )
            return value

        def _process_part(part) -> None:
            qubit_targets = [t for t in targets if isinstance(t, Qubit)]
            bit_targets = [t for t in targets if isinstance(t, Bit)]
            if isinstance(part, GatePipeByName):
                if part.name in seen:
                    raise SpinachError(f"cyclic instruction reference: {part.name!r} refers to itself")
                sub, scope = Backend.__lookup_scoped(index, part.name)
                if not isinstance(sub, GatePipeline):
                    raise SpinachError(
                        f"unknown instruction {part.name!r} — declare it first with '<name> : <pipeline>'"
                    )
                if sub.scope is not None:
                    scope = ChainMap(sub.scope, scope)
                Backend.__execute_pipeline_for_targets(
                    targets, sub, c, scope, cond,
                    seen=seen | {part.name},
                    dagger=dagger != part.rev,
                )
                return
            if isinstance(part, PipelineCall):
                if part.name in seen:
                    raise SpinachError(f"cyclic instruction reference: {part.name!r} refers to itself")
                sub, scope = Backend.__lookup_scoped(index, part.name)
                if not isinstance(sub, GatePipeline):
                    raise SpinachError(
                        f"unknown instruction {part.name!r} — declare it first with '<name>(params) : <pipeline>'"
                    )
                resolved = [_resolve_arg(a, part.name) for a in part.args]
                params = sub.params or []
                binding = {}
                if params:
                    if len(resolved) == len(params):
                        binding = dict(zip(params, resolved))
                    elif len(resolved) == len(params) - 1 and len(qubit_targets) == 1:
                        binding = dict(zip(params, [qubit_targets[0], *resolved]))
                    else:
                        raise SpinachError(
                            f"instruction {part.name!r} takes {len(params)} argument(s) "
                            f"(or {len(params) - 1} plus the action target), got {len(resolved)}"
                        )
                body = Backend.__substitute(sub.parts, binding)
                if sub.scope is not None:
                    scope = ChainMap(sub.scope, scope)
                Backend.__execute_pipeline_for_targets(
                    targets, GatePipeline(parts=body), c, scope, cond,
                    seen=seen | {part.name},
                    dagger=dagger != part.rev,
                )
                return
            if isinstance(part, PartGroup):
                Backend.__execute_pipeline_for_targets(
                    targets, GatePipeline(parts=part.parts), c, index, cond, seen=seen, dagger=dagger
                )
                return
            if isinstance(part, ControlledPart):
                Backend.__apply_controlled(part, targets, c, index, cond, seen, dagger, _resolve_arg)
                return
            if dagger:
                part = Backend.__adjoint_gate_call(part)
            number_args = [_resolve_arg(x, part.name) for x in part.args]
            full_form = Backend._full_form(part.name, number_args)
            if full_form is not None:
                qubit_targets, number_args = full_form
            # pre-flight lookup (raises before any circuit mutation)
            qubit_fn = Backend.__qubit_dispatch.get(part.name) if qubit_targets else None
            bit_fn = Backend.__bit_dispatch.get(part.name) if bit_targets else None
            if qubit_targets and qubit_fn is None:
                raise SpinachError(f"unknown qubit gate {part.name!r}")
            if bit_targets and bit_fn is None:
                raise SpinachError(
                    f"unknown classical bit operation {part.name!r}. "
                    "Valid: NOT, SET(0/1), AND(b0,b1), OR(b0,b1), XOR(b0,b1), COPY(src)"
                )
            if qubit_fn:
                list(map(lambda q: Backend.__ensure_qubit(c, q), qubit_targets))
                qubit_fn(c, qubit_targets, number_args, cond)
            if bit_fn:
                bit_fn(c, bit_targets, number_args, cond)

        list(map(_process_part, parts))

    @staticmethod
    def __substitute(parts: list, binding: dict) -> list:
        """Replace pipeline parameter names in gate args by their bound values."""
        if not binding:
            return parts

        def _sub_atom(a):
            if isinstance(a, str) and a in binding:
                return binding[a]
            if isinstance(a, list):
                return [_sub_atom(x) for x in a]
            return a

        def _sub_part(p):
            if isinstance(p, GateCall):
                return GateCall(name=p.name, args=[_sub_atom(a) for a in p.args])
            if isinstance(p, PipelineCall):
                return PipelineCall(name=p.name, args=[_sub_atom(a) for a in p.args], rev=p.rev)
            if isinstance(p, PartGroup):
                return PartGroup(parts=[_sub_part(x) for x in p.parts])
            if isinstance(p, ControlledPart):
                return ControlledPart(inner=_sub_part(p.inner), controls=[_sub_atom(a) for a in p.controls])
            return p

        return [_sub_part(p) for p in parts]

    @staticmethod
    def __collect_part_qubits(part, index: dict, seen: frozenset) -> list:  # pylint: disable=too-many-branches
        """All qubits referenced by name or index inside a part (for control boxes)."""
        found: list = []

        def _add(value) -> None:
            if isinstance(value, Qubit) and value not in found:
                found.append(value)

        def _walk_atom(a, sc) -> None:
            if isinstance(a, str):
                v = Backend.__lookup(sc, a)
                if isinstance(v, Qubit):
                    _add(v)
            elif isinstance(a, int) and not isinstance(a, bool) and a >= 0:
                _add(Qubit(Backend.DEFAULT_QUBIT_REGISTER, a))
            elif isinstance(a, list):
                for x in a:
                    _walk_atom(x, sc)

        def _walk(p, sc, sn) -> None:  # pylint: disable=too-many-branches,too-many-statements
            if isinstance(p, GateCall):
                for a in p.args:
                    _walk_atom(a, sc)
            elif isinstance(p, (GatePipeByName, PipelineCall)):
                if p.name in sn:
                    return
                sub, scope = Backend.__lookup_scoped(sc, p.name)
                if isinstance(sub, GatePipeline):
                    for q in sub.parts:
                        _walk(q, ChainMap(sub.scope, scope) if sub.scope else scope, sn | {p.name})
                if isinstance(p, PipelineCall):
                    for a in p.args:
                        _walk_atom(a, sc)
            elif isinstance(p, PartGroup):
                for q in p.parts:
                    _walk(q, sc, sn)
            elif isinstance(p, ControlledPart):
                _walk(p.inner, sc, sn)
                for a in p.controls:
                    _walk_atom(a, sc)

        _walk(part, index, seen)
        return found

    @staticmethod
    def __apply_controlled(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        part: ControlledPart,
        targets: list,
        c: Circuit,
        index: dict,
        cond: Optional[dict],
        seen: frozenset,
        dagger: bool,
        resolve_arg,
    ) -> None:
        """Apply `inner ~ controls`: build the inner circuit in a sub-circuit and
        wrap it in a pytket QControlBox (quantum-controlled operation)."""
        if cond:
            raise SpinachError(
                "cannot combine a classical 'if' condition with a quantum '~' control on the same gate"
            )
        inner = part.inner
        if isinstance(inner, GateCall) and inner.name in Backend._NON_REVERSIBLE:
            raise SpinachError(f"'{inner.name}' is not unitary and cannot be quantum-controlled with '~'")
        controls = [Backend.__qubit_arg(c, resolve_arg(a, "~")) for a in part.controls]
        qubit_targets = [t for t in targets if isinstance(t, Qubit)]
        if not qubit_targets:
            raise SpinachError("a '~' controlled gate needs at least one qubit target")
        if set(controls) & set(qubit_targets):
            raise SpinachError("control qubit and target qubit must differ in a '~' controlled gate")
        involved = list(qubit_targets)
        for q in Backend.__collect_part_qubits(inner, index, seen):
            if q not in involved:
                involved.append(q)
        sub = Circuit()
        for q in involved:
            sub.add_qubit(q)
        Backend.__execute_pipeline_for_targets(
            qubit_targets, GatePipeline(parts=[inner]), sub, index, dagger=dagger, seen=seen
        )
        for q in [*controls, *involved]:
            Backend.__ensure_qubit(c, q)
        c.add_qcontrolbox(
            QControlBox(CircBox(sub), len(controls)),
            [*controls, *sub.qubits],
        )

    @staticmethod
    def __handle_pipeline(
        target: Qubit,
        pipeline: GatePipeline,
        c: Circuit,
        index: dict,
        cond: Optional[dict] = None,
    ):
        """Single-target wrapper used by the conditional-action path."""
        Backend.__execute_pipeline_for_targets([target], pipeline, c, index, cond)

    # ── Action handlers ──
    @staticmethod
    def __resolve_targets(raw_target, c: Circuit, index: dict) -> list:
        """Resolve an action target to a flat list of Qubit / Bit objects."""
        raws = (
            raw_target if isinstance(raw_target, list)
            else list(c.qubits) if raw_target == "*"
            else [raw_target]
        )

        def _resolve(raw, scope) -> list:
            match raw:
                case Qubit() | Bit():
                    return [raw]
                case bool():
                    raise SpinachError(f"unsupported target {raw!r}")
                case int():
                    if raw < 0:
                        raise SpinachError(f"qubit index must be non-negative, got {raw}")
                    return [Qubit(Backend.DEFAULT_QUBIT_REGISTER, raw)]
                case str():
                    value, inner = Backend.__lookup_scoped(scope, raw)
                    if value is None:
                        raise SpinachError(
                            f"unknown name {raw!r} — declare it first "
                            "('<name> : q <i>', '<name> : b <i>' or '<name> : [...]'), "
                            "or import it ('import m' / 'from m import ...')"
                        )
                    if isinstance(value, list):
                        return [t for item in value for t in _resolve(item, inner)]
                    if isinstance(value, GatePipeline):
                        raise SpinachError(f"{raw!r} is an instruction, not a qubit or bit target")
                    return [value]
                case _:
                    raise SpinachError(f"unsupported target type: {type(raw).__name__}")

        return [t for raw in raws for t in _resolve(raw, index)]

    @staticmethod
    def __handle_action(action: Action, c: Circuit, index: dict):
        """Handle an unconditional action — resolve targets, resolve pipeline, execute."""
        targets = Backend.__resolve_targets(action.target, c, index)
        pipeline = action.instruction
        if isinstance(pipeline, str):
            pipeline = Backend.__lookup(index, pipeline)
        if not isinstance(pipeline, GatePipeline):
            raise SpinachError(f"pipeline is not a GatePipeline (got {type(pipeline).__name__})")
        count = action.count if action.count is not None else 1
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise SpinachError(f"repeat count must be a non-negative integer, got {action.count!r}")
        for _ in range(count):
            Backend.__execute_pipeline_for_targets(targets, pipeline, c, index)

    # ── Classical conditions (if / if-else) ──
    @staticmethod
    def __resolve_cond_bits(name: str, index: dict) -> list:
        """Resolve a condition name to a list of Bits (a bit-list reads as a little-endian int)."""
        value, scope = Backend.__lookup_scoped(index, name)
        if value is None:
            raise SpinachError(
                f"unknown name {name!r} used as condition. "
                "Declare it first with '<name> : b <index>' or '<name> : [<bits>]'."
            )
        items = value if isinstance(value, list) else [value]
        bits = []
        for item in items:
            if isinstance(item, Bit):
                bits.append(item)
            elif isinstance(item, int) and not isinstance(item, bool) and item >= 0:
                bits.append(Bit(Backend.DEFAULT_BIT_REGISTER, item))
            elif isinstance(item, str):
                v = Backend.__lookup(scope, item)
                if not isinstance(v, Bit):
                    raise SpinachError(f"{item!r} in condition {name!r} is not a classical bit")
                bits.append(v)
            else:
                raise SpinachError(f"condition {name!r} must contain only classical bits")
        return bits

    @staticmethod
    def __compare_expr(bits: list, op: str, value) -> object:  # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        """Build a pytket LogicExp comparing the little-endian bit-list `bits` to `value`."""
        n = len(bits)
        v = int(value)
        if isinstance(value, float) and not float(value).is_integer():
            raise SpinachError(f"comparison value must be an integer, got {value!r}")
        if not 0 <= v < 2 ** n:
            raise SpinachError(
                f"value {v} out of range for {n} bit(s) (0..{2 ** n - 1}) in condition"
            )
        vb = [(v >> i) & 1 for i in range(n)]
        eq_terms = [logic_exp.BitEq(bits[i], vb[i]) for i in range(n)]
        neq_terms = [logic_exp.BitNeq(bits[i], vb[i]) for i in range(n)]
        eq = functools.reduce(lambda a, b: a & b, eq_terms)
        neq = functools.reduce(lambda a, b: a | b, neq_terms)
        const_false = eq_terms[0] & neq_terms[0]
        lt_terms = []
        gt_terms = []
        for i in range(n):
            higher = [logic_exp.BitEq(bits[j], vb[j]) for j in range(i + 1, n)]
            if vb[i] == 1:
                term = logic_exp.BitEq(bits[i], 0)
                for h in higher:
                    term = term & h
                lt_terms.append(term)
            else:
                term = logic_exp.BitEq(bits[i], 1)
                for h in higher:
                    term = term & h
                gt_terms.append(term)
        lt = functools.reduce(lambda a, b: a | b, lt_terms) if lt_terms else const_false
        gt = functools.reduce(lambda a, b: a | b, gt_terms) if gt_terms else const_false
        return {
            "==": eq,
            "!=": neq,
            "<": lt,
            "<=": lt | eq,
            ">": gt,
            ">=": gt | eq,
        }[op]

    @staticmethod
    def __build_cond(cond, index: dict, negate: bool = False):
        """Build a pytket LogicExp from a Cond AST node (negate=True for the else branch)."""
        if isinstance(cond, BitCond):
            bits = Backend.__resolve_cond_bits(cond.name, index)
            if len(bits) != 1:
                raise SpinachError(f"condition bit {cond.name!r} must be a single classical bit")
            return logic_exp.BitEq(bits[0], 0) if negate else logic_exp.BitEq(bits[0], 1)
        if isinstance(cond, CompareCond):
            bits = Backend.__resolve_cond_bits(cond.name, index)
            op = cond.op
            if negate:
                op = {"==": "!=", "!=": "==", "<": ">=", "<=": ">", ">": "<=", ">=": "<"}[op]
            return Backend.__compare_expr(bits, op, cond.value)
        if isinstance(cond, NotCond):
            return Backend.__build_cond(cond.cond, index, not negate)
        if isinstance(cond, AndCond):
            exprs = [Backend.__build_cond(x, index, negate) for x in cond.conds]
            combine = (lambda a, b: a | b) if negate else (lambda a, b: a & b)
            return functools.reduce(combine, exprs)
        if isinstance(cond, OrCond):
            exprs = [Backend.__build_cond(x, index, negate) for x in cond.conds]
            combine = (lambda a, b: a & b) if negate else (lambda a, b: a | b)
            return functools.reduce(combine, exprs)
        raise SpinachError(f"unknown condition node {type(cond).__name__}")

    @staticmethod
    def __handle_conditional_action(action: ConditionalAction, c: Circuit, index: dict):  # pylint: disable=too-many-locals
        """Handle a classically conditioned action (if / if-else)."""
        if isinstance(action.condition, BitCond):
            bits = Backend.__resolve_cond_bits(action.condition.name, index)
            if len(bits) != 1:
                raise SpinachError(f"condition bit {action.condition.name!r} must be a single classical bit")
            Backend.__ensure_bit(c, bits[0])
            if_cond = {"condition_bits": [bits[0]], "condition_value": 1}
            else_cond = {"condition_bits": [bits[0]], "condition_value": 0}
        else:
            if_cond = {"condition": Backend.__build_cond(action.condition, index)}
            else_cond = {"condition": Backend.__build_cond(action.condition, index, negate=True)}
        targets = Backend.__resolve_targets(action.target, c, index)

        def _handle_target(target: Qubit) -> None:
            if not isinstance(target, Qubit):
                raise SpinachError(f"conditional action target is not a Qubit (got {type(target).__name__})")
            Backend.__ensure_qubit(c, target)
            Backend.__handle_pipeline(target, action.if_pipeline, c, index, cond=if_cond)
            if action.else_pipeline is not None:
                Backend.__handle_pipeline(target, action.else_pipeline, c, index, cond=else_cond)

        list(map(_handle_target, targets))

    # ── Public API ──
    @staticmethod
    def __register(index: dict, name: str, value) -> None:
        if name in index:
            raise SpinachError(f"name {name!r} is declared more than once")
        index[name] = value

    @staticmethod
    def compile_to_circuit(ast_nodes, base_dir="."):
        """Generate a tket circuit from ast nodes.

        Declarations and imports are collected first — so a pipeline may
        reference an instruction declared later, and duplicate names are
        rejected — then actions run in source order. Declared qubits/bits are
        added to the circuit immediately, so the `*` wildcard covers every
        declared qubit. `base_dir` is the directory used to resolve imports.
        """
        c = Circuit()
        index: dict = {Backend._SYMBOLS_KEY: {}}
        cache: dict = {}

        def _declare(node) -> None:
            match node:
                case QubitDeclaration(name=name, qubit=qubit):
                    Backend.__register(index, name, qubit)
                    Backend.__ensure_qubit(c, qubit)
                case BitDeclaration(name=name, bit=bit):
                    Backend.__register(index, name, bit)
                    Backend.__ensure_bit(c, bit)
                case ListDeclaration(name=name, items=items):
                    Backend.__register(index, name, list(items))
                case InstructionDeclaration(name=name, pipeline=pipeline):
                    Backend.__register(index, name, pipeline)
                case Import():
                    top = import_module(node, base_dir, cache, [])
                    Backend.__register(index, node.alias or node.module.split(".")[0], top)
                case FromImport():
                    from_import_module(
                        node, base_dir, cache, [],
                        lambda name, value: Backend.__register(index, name, value),
                    )
                case Export():
                    pass

        def _execute(node) -> None:
            match node:
                case Action():
                    Backend.__handle_action(node, c, index)
                case ConditionalAction():
                    Backend.__handle_conditional_action(node, c, index)

        list(map(_declare, ast_nodes))
        list(map(_execute, ast_nodes))
        return c

    @staticmethod
    def bind_symbols(circuit: Circuit, params: dict) -> None:
        """Bind symbolic parameters (e.g. RZ(theta)) to concrete values on a circuit."""
        free = circuit.free_symbols()
        unknown = [k for k in params if sympy.Symbol(k) not in free]
        if unknown:
            raise SpinachError(
                f"parameter(s) not used in the program: {', '.join(sorted(unknown))}"
            )
        circuit.symbol_substitution({sympy.Symbol(k): v for k, v in params.items()})
        remaining = circuit.free_symbols()
        if remaining:
            raise SpinachError(
                "unbound symbolic parameter(s): "
                + ", ".join(sorted(str(s) for s in remaining))
                + " — bind them with params={...} or --set name=value"
            )

    @staticmethod
    def compile_to_openqasm(circuit: Circuit) -> str:
        """Create a qasm representation of a tket circuit.

        Falls back to the hqslib1 header when the circuit uses features
        (classical logic, per-bit conditions) that qelib1 cannot express.
        """
        try:
            return circuit_to_qasm_str(circuit)
        except QASMUnsupportedError:
            return circuit_to_qasm_str(circuit, header="hqslib1")
    @staticmethod
    def compile_to_json(circuit: Circuit) -> str:
        """create a json representation of a tket circuit"""
        return json.dumps(circuit.to_dict(), indent=2, sort_keys=True)
    @staticmethod
    def compile_to_cirq_python(circuit: Circuit) -> str:
        """create a python with cirq code representation of a tket circuit"""
        try:
            from pytket.extensions.cirq import tk_to_cirq  # pylint: disable=import-outside-toplevel
        except ImportError as exc:
            raise ImportError(
                "Cirq output requires pytket-cirq. "
                "Install it with: pip install spinachlang"
            ) from exc
        cirq_circ = tk_to_cirq(circuit)
        return f"import cirq\n\ncircuit = {repr(cirq_circ)}\nprint(circuit)"
    @staticmethod
    def compile_to_quil(circuit: Circuit) -> str:
        """Create a Quil code representation of a tket circuit.
        Requires pytket-pyquil, which is only available on Python <=3.12.
        Its transitive deps quil==0.17.0 and qcs-sdk-python==0.20.1 are Rust
        extensions compiled against pyo3==0.20.x (max Python 3.12); they ship
        no cp313 wheels and their sdist cannot build on Python 3.13+.
        Install with: uv pip install "spinachlang[pyquil]"  (Python <=3.12 only)
        """
        try:
            from pytket.extensions.pyquil import tk_to_pyquil  # pylint: disable=import-outside-toplevel
        except ImportError as exc:
            raise ImportError(
                "Quil output requires pytket-pyquil (Python <=3.12 only). "
                'Install it with: pip install "spinachlang[pyquil]"  '
                "Note: pytket-pyquil's transitive deps quil==0.17.0 and "
                "qcs-sdk-python==0.20.1 use pyo3==0.20.x which does not "
                "support Python 3.13+."
            ) from exc
        pyquil_prog = tk_to_pyquil(circuit)
        return pyquil_prog.out()
    @staticmethod
    def compile_to_latex(circuit: Circuit) -> str:
        """Create a LaTeX/TikZ circuit diagram (quantikz package) from a tket circuit.
        Uses pytket's built-in to_latex_file() via a temporary file and returns
        the full .tex document as a string. No extra package required beyond pytket core.
        """
        tmp_fd, tmp_path = tempfile.mkstemp(suffix=".tex")
        os.close(tmp_fd)
        try:
            circuit.to_latex_file(tmp_path)
            with open(tmp_path, encoding="utf-8") as f:
                return f.read()
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    @staticmethod
    def compile_to_qir(circuit: Circuit) -> str:
        """Create a QIR (Quantum Intermediate Representation) LLVM IR text from a tket circuit.
        QIR is the Microsoft-led standard for representing quantum programs as LLVM IR.
        Requires the pytket-qir optional package.
        """
        try:
            from pytket.qir import pytket_to_qir, QIRFormat  # pylint: disable=import-outside-toplevel
        except ImportError as exc:
            raise ImportError(
                "QIR output requires pytket-qir. "
                "Install it with: pip install spinachlang"
            ) from exc
        result = pytket_to_qir(circuit, name="spinach_circuit", qir_format=QIRFormat.STRING)
        if result is None:
            raise SpinachError(
                "pytket_to_qir returned None — the circuit may contain operations "
                "not yet supported by the QIR profile. Try adding measurements."
            )
        return result
    @staticmethod
    def compile_to_braket(circuit: Circuit) -> str:
        """Create an Amazon Braket OpenQASM 3.0 representation of a tket circuit.
        Returns the OpenQASM 3.0 source string as used by AWS Braket devices.
        Requires the pytket-braket optional package.
        """
        try:
            from pytket.extensions.braket import tk_to_braket  # pylint: disable=import-outside-toplevel
            from braket.circuits.serialization import IRType    # pylint: disable=import-outside-toplevel
        except ImportError as exc:
            raise ImportError(
                "Braket output requires pytket-braket. "
                "Install it with: pip install spinachlang"
            ) from exc
        braket_circuit = tk_to_braket(circuit)[0]
        return braket_circuit.to_ir(IRType.OPENQASM).source
