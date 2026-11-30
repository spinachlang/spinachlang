"""Tests for the higher-level abstractions:
symbolic parameters + parameterized pipelines, quantum control (~),
rich classical conditions, basis measurement (MX/MY/MZ), state prep (PREP),
the bundled stdlib, and compiler safety checks."""

import subprocess
import sys
import unittest

import numpy as np
import sympy
from pytket import Qubit, Bit
from pytket.circuit import OpType

from spinachlang.errors import SpinachError
from spinachlang.spinach import Spinach
from spinachlang.backend import Backend


def _circuit(code, **kw):
    return Spinach.create_circuit(code, **kw)


def _qasm(code, **kw):
    return Spinach.compile(code, "qasm", **kw)


def _ops(code):
    return [(cmd.op.type, [q.index[0] if hasattr(q, "index") else q for q in cmd.qubits])
            for cmd in _circuit(code).get_commands()]


class TestSymbolicParameters(unittest.TestCase):
    """Undeclared names in gate angle positions become symbolic parameters."""

    def test_free_symbol_in_circuit(self):
        c = _circuit("0 -> RZ(theta)")
        self.assertIn(sympy.Symbol("theta"), c.free_symbols())

    def test_qasm_exports_symbol(self):
        qasm = _qasm("0 -> RZ(theta)")
        self.assertIn("rz((theta)*pi)", qasm)

    def test_bind_params_via_api(self):
        c = _circuit("0 -> RZ(theta) | RX(phi)", params={"theta": 0.5, "phi": 0.25})
        self.assertEqual(c.free_symbols(), set())
        qasm = Spinach.export(c, "qasm")
        self.assertIn("rz(0.5*pi)", qasm)
        self.assertIn("rx(0.25*pi)", qasm)

    def test_unbound_symbol_raises_on_bind(self):
        with self.assertRaises(SpinachError) as ctx:
            _circuit("0 -> RZ(theta)", params={"phi": 1.0})
        self.assertIn("not used", str(ctx.exception))

    def test_symbol_in_wrong_position_raises(self):
        with self.assertRaises(SpinachError):
            _circuit("0 -> CX(theta)")


class TestParameterizedPipelines(unittest.TestCase):
    """rot(t, u) : RZ(t) | RX(u)  called as  q -> rot(0.25, theta)"""

    def test_call_with_literals(self):
        qasm = _qasm("rot(t) : RZ(t)\n0 -> rot(0.25)")
        self.assertIn("rz(0.25*pi)", qasm)

    def test_call_with_symbol(self):
        c = _circuit("rot(t) : RZ(t)\n0 -> rot(theta)")
        self.assertIn(sympy.Symbol("theta"), c.free_symbols())

    def test_target_fills_first_param(self):
        # bell(self, other) called with one arg: target binds to `self`
        code = "bell(self, other) : H | FCX(other)\n0 -> X\n1 -> bell(0)\n"
        # X on q1, then H on q0 + CX(0 -> 1)... wait: target is q1? no: `1 -> bell(0)`
        c = _circuit("bell(self, other) : H | FCX(other)\n1 -> bell(0)")
        ops = [(cmd.op.type, tuple(q.index[0] for q in cmd.qubits)) for cmd in c.get_commands()]
        self.assertEqual(ops, [(OpType.H, (1,)), (OpType.CX, (1, 0))])

    def test_wrong_arg_count_raises(self):
        with self.assertRaises(SpinachError) as ctx:
            _circuit("rot(t, u) : RZ(t) | RX(u)\n0 -> rot(0.5, 0.6, 0.7)")
        self.assertIn("argument", str(ctx.exception))

    def test_call_reverse(self):
        # p | p <- is the identity even for parameterized calls
        c = _circuit("rot(t) : RZ(t) | H\n0 -> rot(0.25) | rot(0.25) <-")
        self.assertTrue(np.allclose(c.get_statevector(), [1, 0]))

    def test_call_unknown_pipeline_raises(self):
        with self.assertRaises(SpinachError):
            _circuit("0 -> nosuch(1)")


class TestQuantumControl(unittest.TestCase):
    """target -> GATE ~ ctrl  (quantum-controlled operation)"""

    def test_control_structure(self):
        c = _circuit("1 -> X ~ 0")
        types = [cmd.op.type for cmd in c.get_commands()]
        self.assertIn(OpType.QControlBox, types)

    def test_control_semantics(self):
        # control |0>: target untouched
        c = _circuit("1 -> X ~ 0")
        sv = c.get_statevector()
        self.assertTrue(np.allclose(sv, [1, 0, 0, 0]))
        # control |1>: target flipped -> q0=1 and q1=1 -> index 3
        c2 = _circuit("0 -> X\n1 -> X ~ 0")
        sv2 = c2.get_statevector()
        self.assertTrue(np.allclose(sv2, [0, 0, 0, 1]))

    def test_control_list(self):
        c = _circuit("2 -> X ~ [0, 1]")
        types = [cmd.op.type for cmd in c.get_commands()]
        self.assertIn(OpType.QControlBox, types)

    def test_control_group(self):
        c = _circuit("2 -> (H | X) ~ 0")
        self.assertIn(OpType.QControlBox, [cmd.op.type for cmd in c.get_commands()])

    def test_control_named_pipeline(self):
        c = _circuit("p : H | X\n2 -> p ~ 0")
        self.assertIn(OpType.QControlBox, [cmd.op.type for cmd in c.get_commands()])

    def test_control_in_pipeline_adjoint_cancels(self):
        c = _circuit("p : X ~ 0\n1 -> p | p <-")
        sv = c.get_statevector()
        self.assertTrue(np.allclose(sv, [1, 0, 0, 0]))

    def test_control_equals_target_raises(self):
        with self.assertRaises(SpinachError):
            _circuit("0 -> X ~ 0")

    def test_control_with_if_raises(self):
        with self.assertRaises(SpinachError):
            _circuit("b : b 0\n1 -> X ~ 0 if b")

    def test_control_non_unitary_raises(self):
        with self.assertRaises(SpinachError):
            _circuit("1 -> M ~ 0")


class TestRichConditions(unittest.TestCase):
    """if bs == 3, and/or/not, comparisons on bit lists"""

    def _cond_circuit(self, cond_src):
        return _circuit(
            "b0 : b 0\nb1 : b 1\nbs : [b0, b1]\n0 -> M(b0)\n1 -> M(b1)\n2 -> X if " + cond_src
        )

    def test_compare_eq(self):
        c = self._cond_circuit("bs == 3")
        types = [cmd.op.type for cmd in c.get_commands()]
        self.assertIn(OpType.Conditional, types)
        self.assertIn(OpType.ClExpr, types)

    def test_compare_ops_and_bool(self):
        for cond_src in ["bs != 3", "bs < 2", "bs <= 2", "bs > 1", "bs >= 1",
                         "b0 and b1", "b0 or b1", "not b0", "b0 and not b1",
                         "(bs == 3) or b0"]:
            c = self._cond_circuit(cond_src)  # must compile
            self.assertIn(OpType.Conditional, [cmd.op.type for cmd in c.get_commands()])

    def test_else_branch(self):
        c = self._cond_circuit("bs == 3 else Z")
        conds = [cmd for cmd in c.get_commands() if cmd.op.type == OpType.Conditional]
        self.assertEqual(len(conds), 2)

    def test_qasm_hqslib1_export(self):
        qasm = _qasm("b0 : b 0\nb1 : b 1\nbs : [b0, b1]\n0 -> M(b0)\n1 -> M(b1)\n2 -> X if bs == 3")
        self.assertIn("if", qasm)

    def test_value_out_of_range_raises(self):
        with self.assertRaises(SpinachError) as ctx:
            self._cond_circuit("bs == 4")
        self.assertIn("out of range", str(ctx.exception))

    def test_unknown_condition_name_raises(self):
        with self.assertRaises(SpinachError):
            self._cond_circuit("ghost == 1")

    def test_single_bit_still_legacy_path(self):
        c = _circuit("b0 : b 0\n0 -> M(b0)\n1 -> X if b0")
        conds = [cmd for cmd in c.get_commands() if cmd.op.type == OpType.Conditional]
        self.assertEqual(len(conds), 1)


class TestBasisMeasurement(unittest.TestCase):
    """MX / MY / MZ measure in the X / Y / Z basis"""

    def test_mx_structure(self):
        ops = _ops("0 -> MX")
        self.assertEqual(ops[0][0], OpType.H)
        self.assertEqual(ops[1][0], OpType.Measure)

    def test_my_structure(self):
        ops = _ops("0 -> MY")
        self.assertEqual([t for t, _ in ops], [OpType.Sdg, OpType.H, OpType.Measure])

    def test_mz_is_plain_measure(self):
        ops = _ops("0 -> MZ")
        self.assertEqual([t for t, _ in ops], [OpType.Measure])

    def test_mx_with_bit(self):
        c = _circuit("b0 : b 0\n0 -> MX(b0)")
        meas = [cmd for cmd in c.get_commands() if cmd.op.type == OpType.Measure]
        self.assertEqual(meas[0].bits[0], Bit("c", 0))

    def test_basis_measure_not_reversible(self):
        with self.assertRaises(SpinachError):
            _circuit("p : MX\n0 -> p <-")

    def test_mx_semantics_on_plus_state(self):
        # |+> measured in X basis always gives 0
        from pytket.extensions.qiskit import AerBackend  # pylint: disable=import-outside-toplevel
        c = _circuit("0 -> H\n0 -> MX")
        backend = AerBackend()
        compiled = backend.get_compiled_circuit(c)
        handle = backend.process_circuit(compiled, n_shots=200)
        counts = backend.get_result(handle).get_counts()
        self.assertEqual(set(counts), {(0,)})


class TestStatePrep(unittest.TestCase):
    """PREP([amplitudes]) -> qubits"""

    def test_prep_one_qubit(self):
        c = _circuit("0 -> X\nqs : [q 0]\nqs -> PREP([0, 1])")
        # PREP after X: prep |1> onto q0 -> state |1>
        sv = _circuit("qs : [q 0]\nqs -> PREP([0, 1])").get_statevector()
        self.assertTrue(np.allclose(sv, [0, 1]))

    def test_prep_two_qubits_ordering(self):
        # amps index bit0 = first target qubit (little-endian)
        c = _circuit("qs : [q 0, q 1]\nqs -> PREP([0, 0, 1, 0])")
        sv = c.get_statevector()
        self.assertTrue(np.allclose(sv, [0, 0, 1, 0]))  # q1 = 1

    def test_prep_autonormalizes(self):
        c = _circuit("qs : [q 0]\nqs -> PREP([1, 1])")
        sv = c.get_statevector()
        self.assertTrue(np.allclose(sv, [1 / np.sqrt(2), 1 / np.sqrt(2)]))

    def test_prep_named_amplitude_list(self):
        c = _circuit("amps : [0, 1]\nqs : [q 0]\nqs -> PREP(amps)")
        self.assertTrue(np.allclose(c.get_statevector(), [0, 1]))

    def test_prep_wrong_count_raises(self):
        with self.assertRaises(SpinachError) as ctx:
            _circuit("qs : [q 0, q 1]\nqs -> PREP([1, 0, 0])")
        self.assertIn("2^2", str(ctx.exception))

    def test_prep_in_conditional_raises(self):
        with self.assertRaises(SpinachError):
            _circuit("b : b 0\nqs : [q 0]\nqs -> PREP([1, 0]) if b")

    def test_prep_not_reversible(self):
        with self.assertRaises(SpinachError):
            _circuit("p : PREP([1, 0])\n0 -> p <-")

    def test_prep_qasm_export(self):
        qasm = _qasm("qs : [q 0]\nqs -> PREP([0, 1])")
        self.assertIn("qreg", qasm)


class TestStdlib(unittest.TestCase):
    """Bundled standard library (spinachlang/stdlib) is importable out of the box."""

    def test_bell(self):
        # 1 -> bell(0): self=q1 gets H, FCX(0) = CX(q1 -> q0) -> Bell state
        c = _circuit("from bell import bell\n1 -> bell(0)")
        sv = c.get_statevector()
        # index = q0 + 2*q1: (|00> + |11>)/sqrt2 -> indices 0 and 3
        self.assertTrue(np.allclose(sv, [1 / np.sqrt(2), 0, 0, 1 / np.sqrt(2)]))

    def test_bell_with_input_state(self):
        c = _circuit("from bell import bell\n0 -> X\n1 -> bell(0)")
        sv = c.get_statevector()
        # X on q0 -> |q0=1>; H q1, CX q1->q0: (|10> - ... ) -> indices 1 and 2 with 1/sqrt2
        self.assertTrue(np.allclose(np.abs(sv), [0, 1 / np.sqrt(2), 1 / np.sqrt(2), 0]))

    def test_ghz3(self):
        c = _circuit("from ghz import ghz3\n0 -> ghz3(1, 2)")
        sv = c.get_statevector()
        self.assertTrue(np.allclose(sv, [1 / np.sqrt(2), 0, 0, 0, 0, 0, 0, 1 / np.sqrt(2)]))

    def test_qft2_matches_numpy(self):
        c = _circuit("from qft import qft2\n1 -> X\n0 -> qft2(1)")  # input |q0=1, q1=0> -> index 1
        sv = c.get_statevector()
        F = np.array([[1, 1, 1, 1], [1, 1j, -1, -1j], [1, -1, 1, -1], [1, -1j, -1, 1j]]) / 2
        e1 = np.array([0, 1, 0, 0])
        expected = F @ e1
        self.assertTrue(np.allclose(sv, expected), f"got {sv}, want {expected}")

    def test_stdlib_shadowed_by_local_file(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "bell.sph"), "w", encoding="utf-8") as f:
                f.write("export : [bell]\nbell(self, other) : X | FCX(other)\n")
            code = "from bell import bell\n1 -> bell(0)\n"
            c = Spinach.create_circuit(code, base_dir=d)
            ops = [cmd.op.type for cmd in c.get_commands()]
            self.assertEqual(ops[0], OpType.X)  # local bell wins over stdlib


class TestCliFlags(unittest.TestCase):
    """--set / --max-qubits / --max-depth on the CLI"""

    def _run(self, args, stdin=None):
        return subprocess.run(
            [sys.executable, "-m", "spinachlang", *args],
            input=stdin, capture_output=True, text=True, check=False,
        )

    def test_set_binds_symbol(self):
        r = self._run(["-", "-l", "qasm", "--set", "theta=0.5"], stdin="0 -> RZ(theta)")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("rz(0.5*pi)", r.stdout)

    def test_max_qubits_violation(self):
        r = self._run(["-", "-l", "qasm", "--max-qubits", "1"], stdin="0 -> H\n1 -> H\n")
        self.assertEqual(r.returncode, 3)
        self.assertIn("--max-qubits", r.stderr)

    def test_max_depth_ok(self):
        r = self._run(["-", "-l", "qasm", "--max-depth", "5"], stdin="0 -> H | X\n")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_bad_set_value(self):
        r = self._run(["-", "-l", "qasm", "--set", "theta=abc"], stdin="0 -> RZ(theta)")
        self.assertEqual(r.returncode, 3)


if __name__ == "__main__":
    unittest.main()
