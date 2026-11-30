"""Tests for Python-style imports: import / import as / from import / export,
dotted module access, the module search path, and error cases."""

import os
import unittest
from pathlib import Path

from pytket import OpType, Qubit

from spinachlang import Spinach
from spinachlang.errors import SpinachError

BELL = """\
export : [bell_pair, q0, q1]
q0 : q 0
q1 : q 1
bell_pair : H | FCX(q1)
secret : X | X
q0 -> H
"""

HELPERS = """\
export : [aux, prep]
aux : q 9
prep : H | S
"""

PKG_INIT = "export : *\n"

CYC_A = "import cyc_b\nx : q 0\n"
CYC_B = "import cyc_a\ny : q 1\n"

BAD_EXPORT = "export : [nope]\nx : q 0\n"


class ImportTestCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.id().split(".")[-1] + "_lib")
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "bell.sph").write_text(BELL)
        (self.base / "utils").mkdir()
        (self.base / "utils" / "__init__.sph").write_text(PKG_INIT)
        (self.base / "utils" / "helpers.sph").write_text(HELPERS)
        (self.base / "cyc_a.sph").write_text(CYC_A)
        (self.base / "cyc_b.sph").write_text(CYC_B)
        (self.base / "bad.sph").write_text(BAD_EXPORT)
        self.addCleanup(self.tmp.cleanup)

    def compile(self, code, base=None):
        return Spinach.create_circuit(code, base_dir=str(base or self.base))

    def ops(self, code, base=None):
        return [(cmd.op.type, [str(q) for q in cmd.qubits]) for cmd in self.compile(code, base).get_commands()]


class TestImportForms(ImportTestCase):
    def test_import_and_module_attr_pipeline(self):
        ops = self.ops("import bell\n0 -> bell.bell_pair\n")
        self.assertEqual(ops, [(OpType.H, ["q[0]"]), (OpType.CX, ["q[0]", "q[1]"])])

    def test_import_as_and_dotted_target_and_reverse(self):
        ops = self.ops("import bell as b\nb.q0 -> b.bell_pair <-\n")
        self.assertEqual(ops, [(OpType.CX, ["q[0]", "q[1]"]), (OpType.H, ["q[0]"])])

    def test_from_import_used_directly(self):
        ops = self.ops("from bell import bell_pair\n0 -> bell_pair | bell_pair <-\n")
        self.assertEqual([op for op, _ in ops], [OpType.H, OpType.CX, OpType.CX, OpType.H])

    def test_from_import_alias(self):
        ops = self.ops("from bell import q1 as second\n0 -> CX(second)\n")
        self.assertEqual(ops, [(OpType.CX, ["q[1]", "q[0]"])])

    def test_from_import_star(self):
        ops = self.ops("from bell import *\nq0 -> bell_pair\n")
        self.assertEqual([op for op, _ in ops], [OpType.H, OpType.CX])

    def test_submodule_chain(self):
        ops = self.ops("import utils.helpers\nutils.helpers.aux -> utils.helpers.prep\n")
        self.assertEqual(ops, [(OpType.H, ["q[9]"]), (OpType.S, ["q[9]"])])

    def test_submodule_alias(self):
        ops = self.ops("import utils.helpers as h\nh.aux -> h.prep <-\n")
        self.assertEqual(ops, [(OpType.Sdg, ["q[9]"]), (OpType.H, ["q[9]"])])

    def test_dotted_gate_arg(self):
        ops = self.ops("import bell\n0 -> CX(bell.q1)\n")
        self.assertEqual(ops, [(OpType.CX, ["q[1]", "q[0]"])])

    def test_dotted_list_item(self):
        ops = self.ops("import bell\ngrp : [bell.q0, 1]\ngrp -> H\n")
        self.assertEqual(ops, [(OpType.H, ["q[0]"]), (OpType.H, ["q[1]"])])

    def test_dotted_condition_bit(self):
        code = "import bell as b\nb.q0 -> H\nflag : b 3\nb.q0 -> X if flag\n"
        circuit = self.compile(code)
        self.assertIn(OpType.Conditional, [cmd.op.type for cmd in circuit.get_commands()])

    def test_library_actions_are_not_executed(self):
        ops = self.ops("import bell\n0 -> H\n")
        self.assertEqual(ops, [(OpType.H, ["q[0]"])])


class TestImportErrors(ImportTestCase):
    def test_not_exported_from_import(self):
        with self.assertRaises(SpinachError):
            self.compile("from bell import secret\n0 -> secret\n")

    def test_missing_attribute(self):
        with self.assertRaises(SpinachError):
            self.compile("import bell\n0 -> bell.nope\n")

    def test_missing_module(self):
        with self.assertRaises(SpinachError) as ctx:
            self.compile("import nosuchlib\n0 -> H\n")
        self.assertIn("cannot find module 'nosuchlib'", str(ctx.exception))

    def test_circular_import(self):
        with self.assertRaises(SpinachError) as ctx:
            self.compile("import cyc_a\n0 -> H\n")
        self.assertIn("circular import", str(ctx.exception))

    def test_export_of_undeclared_name(self):
        with self.assertRaises(SpinachError) as ctx:
            self.compile("import bad\n0 -> H\n")
        self.assertIn("exports undeclared", str(ctx.exception))

    def test_duplicate_binding(self):
        with self.assertRaises(SpinachError):
            self.compile("import bell\nimport bell as bell\n")
        with self.assertRaises(SpinachError):
            self.compile("q0 : q 7\nfrom bell import q0\n")


class TestImportPaths(ImportTestCase):
    def test_spinach_path_env(self):
        other = self.base / "elsewhere"
        other.mkdir()
        (other / "remote.sph").write_text("export : *\nrq : q 4\nrpipe : X\n")
        old = os.environ.get("SPINACH_PATH")
        os.environ["SPINACH_PATH"] = str(other)
        try:
            ops = self.ops("import remote\nremote.rq -> remote.rpipe\n", base=self.base / "empty")
        finally:
            if old is None:
                del os.environ["SPINACH_PATH"]
            else:
                os.environ["SPINACH_PATH"] = old
        self.assertEqual(ops, [(OpType.X, ["q[4]"])])

    def test_package_init_sph(self):
        (self.base / "pkg").mkdir()
        (self.base / "pkg" / "__init__.sph").write_text("export : *\npp : q 6\npipeline0 : Y\n")
        ops = self.ops("import pkg\npkg.pp -> pkg.pipeline0\n")
        self.assertEqual(ops, [(OpType.Y, ["q[6]"])])

    def test_module_resolved_relative_to_importing_file(self):
        sub = self.base / "sub"
        sub.mkdir()
        (sub / "inner.sph").write_text("export : *\niq : q 8\nipipe : Z\n")
        (sub / "main.sph").write_text("import inner\ninner.iq -> inner.ipipe\n")
        circuit = Spinach.create_circuit((sub / "main.sph").read_text(), base_dir=str(sub))
        self.assertEqual(
            [(cmd.op.type, [str(q) for q in cmd.qubits]) for cmd in circuit.get_commands()],
            [(OpType.Z, ["q[8]"])],
        )


if __name__ == "__main__":
    unittest.main()
