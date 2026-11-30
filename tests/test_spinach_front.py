"""Frontend tests: Spinach source parses into the expected AST nodes."""

import unittest

from spinachlang.parser import parse_statements
from spinachlang.spinach_types import (
    Action,
    BitDeclaration,
    InstructionDeclaration,
    ListDeclaration,
    QubitDeclaration,
)


class TestSpinachFront(unittest.TestCase):
    def test_bit_naming(self):
        (node,) = parse_statements("alice : b 5")
        self.assertIsInstance(node, BitDeclaration)
        self.assertEqual(node.name, "alice")
        self.assertEqual(str(node.bit), "c[5]")

    def test_qubit_explicit_naming(self):
        (node,) = parse_statements("bob : q 2")
        self.assertIsInstance(node, QubitDeclaration)
        self.assertEqual(node.name, "bob")
        self.assertEqual(str(node.qubit), "q[2]")

    def test_qubit_naming(self):
        (node,) = parse_statements("tom : 3")
        self.assertIsInstance(node, QubitDeclaration)
        self.assertEqual((node.name, str(node.qubit)), ("tom", "q[3]"))

    def test_pipeline_naming(self):
        (node,) = parse_statements("o_o : H | name1")
        self.assertIsInstance(node, InstructionDeclaration)
        self.assertEqual(node.name, "o_o")
        self.assertEqual([p.name for p in node.pipeline.parts], ["H", "name1"])

    def test_pipeline_naming_with_reverse(self):
        (node,) = parse_statements("o_o : name1 <-")
        part = node.pipeline.parts[0]
        self.assertEqual((part.name, part.rev), ("name1", True))

    def test_pipeline_naming_with_name_at_first(self):
        (node,) = parse_statements("o_o : name1 | H")
        self.assertEqual([p.name for p in node.pipeline.parts], ["name1", "H"])

    def test_qubit_list_naming(self):
        (node,) = parse_statements("grp : [alice, bob]")
        self.assertIsInstance(node, ListDeclaration)
        self.assertEqual(node.items, ["alice", "bob"])

    def test_qubit_list_naming_with_numbers(self):
        (node,) = parse_statements("grp : [q 0, 1]")
        self.assertEqual(node.items, [0, 1])

    def test_action(self):
        (node,) = parse_statements("o_o -> H | X")
        self.assertIsInstance(node, Action)
        self.assertEqual(node.target, "o_o")
        self.assertEqual([p.name for p in node.instruction.parts], ["H", "X"])

    def test_action_with_list(self):
        (node,) = parse_statements("[o_o, 2] -> H")
        self.assertEqual(node.target, ["o_o", 2])


if __name__ == "__main__":
    unittest.main()
