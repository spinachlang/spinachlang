"""Regression tests for the bug fixes: adjoint `<-`, named-list targets,
clean errors, repeat counts, forward references, wildcard semantics,
QASM fallback, and Rust/Lark parser equivalence."""

import unittest

import numpy as np
from pytket import OpType, Qubit

from spinachlang import Spinach
from spinachlang.backend import Backend
from spinachlang.errors import SpinachError
from spinachlang.parser import _rust_parse, Parser, parse_statements
from spinachlang.ast_builder import AstBuilder


def _is_identity_up_to_phase(circuit) -> bool:
    u = circuit.get_unitary()
    phase = u[0, 0]
    return bool(np.max(np.abs(u - phase * np.eye(u.shape[0]))) < 1e-9)


class TestReverseIsAdjoint(unittest.TestCase):
    """`name <-` must run the pipeline's unitary inverse, not just reverse order."""

    def test_rot_pair_is_identity(self):
        c = Spinach.create_circuit("rot : RX(0.25)\n0 -> rot | rot <-\n")
        self.assertTrue(_is_identity_up_to_phase(c))

    def test_phase_gates_are_daggered(self):
        c = Spinach.create_circuit("p : H | S | T | RX(0.3)\n0 -> p | p <-\n")
        self.assertTrue(_is_identity_up_to_phase(c))
        types = [cmd.op.type for cmd in c.get_commands()]
        self.assertIn(OpType.Sdg, types)
        self.assertIn(OpType.Tdg, types)

    def test_two_qubit_pipeline_pair_is_identity(self):
        c = Spinach.create_circuit("p : H | CX(1) | RZ(0.2)\n0 -> p | p <-\n")
        self.assertTrue(_is_identity_up_to_phase(c))

    def test_tk1_u2_u3_pairs_are_identity(self):
        for gate in ["TK1(0.1, 0.2, 0.3)", "U2(0.5, 0.25)", "U3(0.1, 0.2, 0.3)", "PX(0.5, 0.25)"]:
            c = Spinach.create_circuit(f"p : {gate}\n0 -> p | p <-\n")
            self.assertTrue(_is_identity_up_to_phase(c), gate)

    def test_two_qubit_parametrized_pairs_are_identity(self):
        for gate in ["FSIM(0.3, 0.7, 1)", "TK2(0.1, 0.2, 0.3, 1)", "PHISWAP(0.4, 0.6, 1)", "ZZPH(0.3, 1)"]:
            c = Spinach.create_circuit(f"p : H | {gate}\n0 -> p | p <-\n")
            self.assertTrue(_is_identity_up_to_phase(c), gate)

    def test_non_reversible_gate_in_reverse_raises(self):
        with self.assertRaises(SpinachError):
            Spinach.create_circuit("p : H | M\n0 -> p <-\n")

    def test_cyclic_instruction_raises(self):
        with self.assertRaises(SpinachError):
            Spinach.create_circuit("aa : bb | H\nbb : aa | X\n0 -> aa\n")

    def test_self_referencing_instruction_raises(self):
        with self.assertRaises(SpinachError):
            Spinach.create_circuit("aa : aa | H\n0 -> aa\n")


class TestNamedLists(unittest.TestCase):
    def test_named_list_of_names(self):
        c = Spinach.create_circuit("alice : q 0\nbob : q 1\ngrp : [alice, bob]\ngrp -> H\n")
        self.assertEqual(len(c.get_commands()), 2)

    def test_named_list_of_indices(self):
        c = Spinach.create_circuit("dracula : [1, 3]\ndracula -> H\n")
        targets = {cmd.qubits[0] for cmd in c.get_commands()}
        self.assertEqual(targets, {Qubit("q", 1), Qubit("q", 3)})

    def test_named_list_mixed(self):
        c = Spinach.create_circuit("a : q 0\nall3 : [a, q 1, 2]\nall3 -> H\n")
        self.assertEqual(len(c.get_commands()), 3)


class TestCleanErrors(unittest.TestCase):
    def test_unknown_target_name(self):
        with self.assertRaises(SpinachError):
            Spinach.create_circuit("tom -> H\n")

    def test_unknown_gate_argument(self):
        with self.assertRaises(SpinachError):
            Spinach.create_circuit("0 -> CX(nope)\n")

    def test_bit_as_gate_argument(self):
        with self.assertRaises(SpinachError):
            Spinach.create_circuit("f : b 0\n0 -> CX(f)\n")

    def test_list_as_gate_argument(self):
        with self.assertRaises(SpinachError):
            Spinach.create_circuit("l : [0, 1]\n0 -> CX(l)\n")

    def test_duplicate_declaration(self):
        with self.assertRaises(SpinachError):
            Spinach.create_circuit("tom : q 0\ntom : b 0\n")

    def test_errors_are_value_errors(self):
        with self.assertRaises(ValueError):
            Spinach.create_circuit("tom -> H\n")


class TestSemantics(unittest.TestCase):
    def test_repeat_count_zero_applies_nothing(self):
        c = Spinach.create_circuit("0 -> 0 X\n")
        self.assertEqual(len(c.get_commands()), 0)

    def test_forward_instruction_reference_works(self):
        c = Spinach.create_circuit("0 -> bell\nbell : H\n")
        self.assertEqual(len(c.get_commands()), 1)

    def test_wildcard_covers_declared_qubits(self):
        c = Spinach.create_circuit("a : q 0\nb : q 1\na -> H\n* -> M\n")
        measures = [cmd for cmd in c.get_commands() if cmd.op.type == OpType.Measure]
        self.assertEqual({m.qubits[0] for m in measures}, {Qubit("q", 0), Qubit("q", 1)})

    def test_empty_program_is_valid(self):
        self.assertEqual(len(Spinach.create_circuit("").get_commands()), 0)
        self.assertEqual(len(Spinach.create_circuit("# only a comment\n").get_commands()), 0)


class TestQasmFallback(unittest.TestCase):
    def test_classical_ops_export_with_hqslib1(self):
        qasm = Spinach.compile("a : b 0\na -> SET(1)\n", "qasm")
        self.assertIn("hqslib1", qasm)

    def test_plain_circuit_keeps_qelib1(self):
        qasm = Spinach.compile("0 -> H | M\n", "qasm")
        self.assertIn("qelib1", qasm)

    def test_per_bit_condition_exports(self):
        qasm = Spinach.compile("f : b 0\ng : b 1\n0 -> X if g\n", "qasm")
        self.assertIn("if(", qasm)


class TestParserEquivalence(unittest.TestCase):
    """The Rust parser and the Lark parser must produce identical circuits."""

    SNIPPETS = [
        "tom : q 0\ntom -> H\n",
        "a : q ancilla 0\nb : q ancilla 1\na -> CX(b)\n",
        "f : b result 3\nf -> SET(1)\n",
        "bell : H | CX(1)\n0 -> 2 bell | bell <-\n",
        "grp : [a, q 1, 2]\na : q 0\ngrp -> H\n",
        "f : b 0\n0 -> (H | X) if f else (Z | S)\n",
        "0 -> H | FCX(q 1) | RZ(0.25)\n* -> M\n",
        "",
        "# comment only\n",
    ]

    def _lark_nodes(self, code):
        return AstBuilder().transform(Parser.get_tree(code))

    def test_rust_and_lark_produce_same_circuit(self):
        if _rust_parse is None:
            self.skipTest("spinach-parser (Rust) not installed")
        for code in self.SNIPPETS:
            with self.subTest(code=code):
                via_rust = Backend.compile_to_circuit(parse_statements(code))
                via_lark = Backend.compile_to_circuit(self._lark_nodes(code))
                self.assertEqual(
                    [(str(c.op.type), [str(q) for q in c.qubits], [str(b) for b in c.bits]) for c in via_rust.get_commands()],
                    [(str(c.op.type), [str(q) for q in c.qubits], [str(b) for b in c.bits]) for c in via_lark.get_commands()],
                )

    def test_rust_parse_error_is_spinach_error(self):
        if _rust_parse is None:
            self.skipTest("spinach-parser (Rust) not installed")
        with self.assertRaises(SpinachError):
            parse_statements("tom -> H X\n")


if __name__ == "__main__":
    unittest.main()
