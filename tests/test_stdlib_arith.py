"""Stdlib arithmetic/comparator tests — every circuit verified against the
classical reference (statevector for <=10 qubits, Aer for larger)."""

import itertools
import unittest

import numpy as np

from spinachlang.spinach import Spinach


def _decls(names):
    return "".join(f"{nm} : q {i}\n" for i, nm in enumerate(names)) + f"qs : [{', '.join(names)}]\n"


def _prep(val, names):
    # names[0] is the most significant bit
    n = len(names)
    return "".join(f"{nm} -> X\n" for i, nm in enumerate(names) if (val >> (n - 1 - i)) & 1)


def _run_idx(code):
    c = Spinach.create_circuit(code)
    sv = c.get_statevector()
    return int(np.argmax(np.abs(sv))), len(c.qubits)


def _bits(idx, nqubits):
    return [(idx >> (nqubits - 1 - i)) & 1 for i in range(nqubits)]


class TestFullAdder(unittest.TestCase):
    def test_all_inputs(self):
        for a, b, ci in itertools.product((0, 1), repeat=3):
            code = (
                _decls(["a", "b", "ci", "co"])
                + "from adder import full_adder\n"
                + _prep(a, ["a"]) + _prep(b, ["b"]) + _prep(ci, ["ci"])
                + "qs -> CIRCBOX(full_adder)\n"
            )
            idx, nq = _run_idx(code)
            qa, qb, qci, qco = _bits(idx, nq)
            s, co = (a + b + ci) & 1, (a + b + ci) >> 1
            self.assertEqual((qb, qco, qa, qci), (s, co, a, ci), f"a={a} b={b} ci={ci}")


class TestRippleAdder(unittest.TestCase):
    def test_adder2_all_inputs(self):
        n = 2
        names = [f"a{i}" for i in range(n)] + [f"b{i}" for i in range(n)] + [f"c{i}" for i in range(n)] + ["co"]
        for av, bv, ci in itertools.product(range(2 ** n), range(2 ** n), (0, 1)):
            code = (
                _decls(names)
                + f"from adder import adder{n}\n"
                + _prep(av, names[:n]) + _prep(bv, names[n:2 * n]) + _prep(ci, [names[3 * n - 1]])
                + f"qs -> CIRCBOX(adder{n})\n"
            )
            idx, nq = _run_idx(code)
            bits = _bits(idx, nq)
            got_b = sum(bits[n + i] << (n - 1 - i) for i in range(n))
            got_co = bits[3 * n]
            exp = av + bv + ci
            self.assertEqual((got_b, got_co), (exp % 2 ** n, exp >> n), f"{av}+{bv}+{ci}")

    def test_adder3_sample(self):
        n = 3
        names = [f"a{i}" for i in range(n)] + [f"b{i}" for i in range(n)] + [f"c{i}" for i in range(n)] + ["co"]
        for av, bv, ci in [(0, 0, 0), (7, 1, 0), (5, 3, 1), (7, 7, 1), (2, 6, 0)]:
            code = (
                _decls(names)
                + f"from adder import adder{n}\n"
                + _prep(av, names[:n]) + _prep(bv, names[n:2 * n]) + _prep(ci, [names[3 * n - 1]])
                + f"qs -> CIRCBOX(adder{n})\n"
            )
            idx, nq = _run_idx(code)
            bits = _bits(idx, nq)
            got_b = sum(bits[n + i] << (n - 1 - i) for i in range(n))
            exp = av + bv + ci
            self.assertEqual((got_b, bits[3 * n]), (exp % 2 ** n, exp >> n), f"{av}+{bv}+{ci}")


class TestComparators(unittest.TestCase):
    def test_eq2_all_inputs(self):
        n = 2
        names = [f"x{i}" for i in range(n)] + [f"y{i}" for i in range(n)] + ["f", "u0"]
        for xv, yv in itertools.product(range(2 ** n), repeat=2):
            code = (
                _decls(names)
                + f"from compare import eq{n}\n"
                + _prep(xv, names[:n]) + _prep(yv, names[n:2 * n])
                + f"qs -> CIRCBOX(eq{n})\n"
            )
            idx, nq = _run_idx(code)
            self.assertEqual(_bits(idx, nq)[2 * n], 1 if xv == yv else 0, f"x={xv} y={yv}")

    def test_eq3_sample(self):
        n = 3
        names = [f"x{i}" for i in range(n)] + [f"y{i}" for i in range(n)] + ["f", "u0", "u1"]
        for xv, yv in [(0, 0), (5, 5), (3, 4), (7, 0)]:
            code = (
                _decls(names)
                + f"from compare import eq{n}\n"
                + _prep(xv, names[:n]) + _prep(yv, names[n:2 * n])
                + f"qs -> CIRCBOX(eq{n})\n"
            )
            idx, nq = _run_idx(code)
            self.assertEqual(_bits(idx, nq)[2 * n], 1 if xv == yv else 0, f"x={xv} y={yv}")

    def test_lt2_all_inputs(self):
        n = 2
        names = [f"x{i}" for i in range(n)] + [f"y{i}" for i in range(n)] + ["f", "aa", "t", "u0", "u1"]
        for xv, yv in itertools.product(range(2 ** n), repeat=2):
            code = (
                _decls(names)
                + f"from compare import lt{n}\n"
                + _prep(xv, names[:n]) + _prep(yv, names[n:2 * n])
                + f"qs -> CIRCBOX(lt{n})\n"
            )
            idx, nq = _run_idx(code)
            self.assertEqual(_bits(idx, nq)[2 * n], 1 if xv < yv else 0, f"x={xv} y={yv}")

    def test_lt3_via_aer(self):
        from pytket.extensions.qiskit import AerBackend  # pylint: disable=import-outside-toplevel
        n = 3
        names = [f"x{i}" for i in range(n)] + [f"y{i}" for i in range(n)] + ["f", "aa", "t", "u0", "u1", "u2"]
        backend = AerBackend()
        for xv, yv in [(0, 1), (1, 0), (3, 3), (6, 2), (2, 6), (7, 7)]:
            code = (
                _decls(names)
                + f"from compare import lt{n}\n"
                + _prep(xv, names[:n]) + _prep(yv, names[n:2 * n])
                + f"qs -> CIRCBOX(lt{n})\n* -> M\n"
            )
            c = Spinach.create_circuit(code)
            compiled = backend.get_compiled_circuit(c)
            handle = backend.process_circuit(compiled, n_shots=50)
            counts = backend.get_result(handle).get_counts()
            flag_idx = c.qubits.index(next(q for q in c.qubits if q.index[0] == 2 * n))
            for outcome in counts:
                self.assertEqual(outcome[flag_idx], 1 if xv < yv else 0, f"x={xv} y={yv}")

    def test_comparator_flag_usable_in_condition(self):
        # flag from lt2 feeds a classical conditional after measurement
        code = (
            "x0 : q 0\nx1 : q 1\ny0 : q 2\ny1 : q 3\nf : q 4\naa : q 5\nt : q 6\nu0 : q 7\nu1 : q 8\n"
            "b : b 0\nqs : [x0, x1, y0, y1, f, aa, t, u0, u1]\n"
            "from compare import lt2\n"
            "x0 -> X\nqs -> CIRCBOX(lt2)\nf -> M(b)\n"
            "x0 -> Z if b\n"
        )
        c = Spinach.create_circuit(code)
        from pytket.circuit import OpType
        self.assertIn(OpType.Conditional, [cmd.op.type for cmd in c.get_commands()])


if __name__ == "__main__":
    unittest.main()
