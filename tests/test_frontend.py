"""Tests for the frontend: source text to AST nodes (Rust parser + json_ast)."""

import unittest

from pytket import Qubit, Bit

from spinachlang.parser import parse_statements, check_syntax
from spinachlang.spinach_types import (
    Action,
    BitDeclaration,
    Export,
    FromImport,
    Import,
    InstructionDeclaration,
    ListDeclaration,
    QubitDeclaration,
)
from spinachlang.errors import SpinachError


class TestFrontend(unittest.TestCase):
    def test_qubit_declaration(self):
        (node,) = parse_statements("o_o : 5")
        self.assertIsInstance(node, QubitDeclaration)
        self.assertEqual(node.name, "o_o")
        self.assertEqual(node.qubit, Qubit("q", 5))

    def test_qubit_declaration_explicit_q_and_register(self):
        (node,) = parse_statements("bob : q 2")
        self.assertEqual(node.qubit, Qubit("q", 2))
        (node,) = parse_statements("a : q ancilla 0")
        self.assertEqual(node.qubit, Qubit("ancilla", 0))

    def test_bit_declaration(self):
        (node,) = parse_statements("result : b 0")
        self.assertIsInstance(node, BitDeclaration)
        self.assertEqual(node.bit, Bit("c", 0))
        (node,) = parse_statements("r : b outcomes 3")
        self.assertEqual(node.bit, Bit("outcomes", 3))

    def test_list_declaration(self):
        (node,) = parse_statements("grp : [alice, q 1, 2]")
        self.assertIsInstance(node, ListDeclaration)
        self.assertEqual(node.items, ["alice", 1, 2])

    def test_instruction_declaration(self):
        (node,) = parse_statements("o_o : H | CX(1)")
        self.assertIsInstance(node, InstructionDeclaration)
        self.assertEqual(node.name, "o_o")
        self.assertEqual([p.name for p in node.pipeline.parts], ["H", "CX"])
        self.assertEqual(node.pipeline.parts[1].args, [1])

    def test_instruction_reverse(self):
        (node,) = parse_statements("o_o : name1 <-")
        part = node.pipeline.parts[0]
        self.assertEqual((part.name, part.rev), ("name1", True))

    def test_action(self):
        (node,) = parse_statements("o_o -> 2 H | X")
        self.assertIsInstance(node, Action)
        self.assertEqual(node.target, "o_o")
        self.assertEqual(node.count, 2)
        self.assertEqual([p.name for p in node.instruction.parts], ["H", "X"])

    def test_action_dotted_target_and_pipeline(self):
        (node,) = parse_statements("b.q0 -> b.bell_pair <-")
        self.assertEqual(node.target, "b.q0")
        part = node.instruction.parts[0]
        self.assertEqual((part.name, part.rev), ("b.bell_pair", True))

    def test_conditional(self):
        cond = parse_statements("q0 -> (H | X) if b0 else Z")[-1]
        self.assertEqual(cond.condition.name, "b0")
        self.assertEqual([p.name for p in cond.else_pipeline.parts], ["Z"])

    def test_import_forms(self):
        nodes = parse_statements(
            "import a.b.c\nimport bell as b\nfrom bell import x, y as z\nfrom m import *\nexport : [x, y]\nexport : *\n"
        )
        self.assertIsInstance(nodes[0], Import)
        self.assertEqual((nodes[0].module, nodes[0].alias), ("a.b.c", None))
        self.assertEqual((nodes[1].module, nodes[1].alias), ("bell", "b"))
        self.assertIsInstance(nodes[2], FromImport)
        self.assertEqual(nodes[2].items, [("x", None), ("y", "z")])
        self.assertTrue(nodes[3].star)
        self.assertIsInstance(nodes[4], Export)
        self.assertEqual(nodes[4].names, ["x", "y"])
        self.assertTrue(nodes[5].star)

    def test_check_syntax_positions(self):
        self.assertIsNone(check_syntax("0 -> H\n"))
        err = check_syntax("0 -> H X\n")
        self.assertIsNotNone(err)
        line, col, msg = err
        self.assertEqual((line, col), (0, 7))
        self.assertIn("X", msg)

    def test_parse_error_is_spinach_error(self):
        with self.assertRaises(SpinachError):
            parse_statements("0 -> H X\n")
        with self.assertRaises(SpinachError):
            parse_statements("tom : q 0.5\n")


if __name__ == "__main__":
    unittest.main()
