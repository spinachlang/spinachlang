"""backend of spinach"""
# pylint: disable=too-many-lines
import json
from collections import ChainMap
import os
import tempfile
from typing import Callable, Optional, Union
from pytket import Circuit, Qubit, Bit
from pytket.qasm import circuit_to_qasm_str
from pytket.qasm.qasm import QASMUnsupportedError
from .errors import SpinachError
from .importer import ModuleNamespace, from_import_module, import_module
from .spinach_types import Export, FromImport, Import
from .spinach_types import (
    GateCall,
    GatePipeByName,
    GatePipeline,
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
        from pytket.circuit import CircBox  # pylint: disable=import-outside-toplevel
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
        "BARRIER":  __handle_barrier_group,
        "PHASE":    __handle_phase_group,
        "CIRCBOX":  __handle_circbox_group,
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
            case _:
                raise SpinachError(f"expected a qubit (index or qubit name), got {arg!r}")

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
    _NON_REVERSIBLE = frozenset({"M", "MEASURE", "RESET", "R", "SET", "AND", "OR", "XOR", "COPY", "CIRCBOX"})

    @staticmethod
    def __adjoint_gate_call(part: GateCall) -> GateCall:
        """Return the adjoint (dagger) of a gate call."""
        name = part.name
        if name in Backend._NON_REVERSIBLE:
            raise SpinachError(
                f"'{name}' is not reversible and cannot appear in a reversed (<-) pipeline"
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
    def __execute_pipeline_for_targets(  # pylint: disable=too-many-arguments,too-many-positional-arguments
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
                raise SpinachError(f"unknown name {x!r} in the arguments of gate {gate_name!r}")
            if isinstance(value, list) or (isinstance(value, GatePipeline) and gate_name != "CIRCBOX"):
                raise SpinachError(
                    f"name {x!r} is not a qubit, bit or number, so it cannot be an argument of {gate_name!r}"
                )
            return value

        def _process_part(part) -> None:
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
            if dagger:
                part = Backend.__adjoint_gate_call(part)
            qubit_targets = [t for t in targets if isinstance(t, Qubit)]
            bit_targets = [t for t in targets if isinstance(t, Bit)]
            number_args = [_resolve_arg(x, part.name) for x in part.args]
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

    @staticmethod
    def __handle_conditional_action(action: ConditionalAction, c: Circuit, index: dict):
        """Handle a classically conditioned action (if / if-else)."""
        condition_bit = Backend.__lookup(index, action.condition_bit)
        if condition_bit is None:
            raise SpinachError(
                f"unknown classical bit {action.condition_bit!r} used as condition. "
                "Declare it first with '<name> : b <index>'."
            )
        if not isinstance(condition_bit, Bit):
            raise SpinachError(
                f"{action.condition_bit!r} is not a classical Bit "
                f"(got {type(condition_bit).__name__})."
            )
        Backend.__ensure_bit(c, condition_bit)
        targets = Backend.__resolve_targets(action.target, c, index)

        def _handle_target(target: Qubit) -> None:
            if not isinstance(target, Qubit):
                raise SpinachError(f"conditional action target is not a Qubit (got {type(target).__name__})")
            Backend.__ensure_qubit(c, target)
            Backend.__handle_pipeline(target, action.if_pipeline, c, index,
                                       cond={"condition_bits": [condition_bit], "condition_value": 1})
            if action.else_pipeline is not None:
                Backend.__handle_pipeline(target, action.else_pipeline, c, index,
                                           cond={"condition_bits": [condition_bit], "condition_value": 0})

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
        index: dict = {}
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
