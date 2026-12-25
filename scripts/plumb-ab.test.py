#!/usr/bin/env python3
"""Self-contained regression suite for scripts/plumb-ab.py (standard library only)."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = str(Path(__file__).resolve().with_name("plumb-ab.py"))


def run_stdin(stdin_text, *flags):
    p = subprocess.run(
        [sys.executable, SCRIPT, "--stdin", "--json", *flags],
        input=stdin_text,
        text=True,
        capture_output=True,
    )
    return p.returncode, json.loads(p.stdout)


def run_cold(cmd_a, cmd_b, *flags):
    p = subprocess.run(
        [sys.executable, SCRIPT, cmd_a, cmd_b, "--json", *flags],
        text=True,
        capture_output=True,
    )
    return p.returncode, json.loads(p.stdout)


def blocks(abba_r, baab_r, n_abba=4, n_baab=4, digest="d"):
    lines = []
    for _ in range(n_abba):
        b = 1000 / abba_r
        lines.append(f"ABBA 1000:{digest} {b:.6f}:{digest} {b:.6f}:{digest} 1000:{digest}")
    for _ in range(n_baab):
        b = 1000 / baab_r
        lines.append(f"BAAB {b:.6f}:{digest} 1000:{digest} 1000:{digest} {b:.6f}:{digest}")
    return "\n".join(lines) + "\n"


class PlumbAbTests(unittest.TestCase):
    def test_order_gap_blocks_borderline_and_guard(self):
        rc, d = run_stdin(blocks(1.08, 1.25), "--blocks", "8", "--parity")
        self.assertEqual((rc, d["verdict"]), (3, "INSUFFICIENT_EVIDENCE"))
        rc, d = run_stdin(blocks(0.98, 1.04), "--blocks", "8", "--parity", "--guard")
        self.assertEqual((rc, d["verdict"]), (3, "INSUFFICIENT_EVIDENCE"))

    def test_order_gap_penalized_clear_wins_pass(self):
        rc, d = run_stdin(blocks(20.0, 23.0), "--blocks", "8", "--parity")
        self.assertEqual((rc, d["verdict"]), (0, "PASS"))
        self.assertAlmostEqual(d["order_gap_pct"], 15.0, delta=0.1)
        rc, d = run_stdin(blocks(1.34, 1.45), "--blocks", "8", "--parity")
        self.assertEqual((rc, d["verdict"]), (0, "PASS"))

    def test_regressions_never_masked_by_order_gap(self):
        rc, d = run_stdin(blocks(0.40, 0.50), "--blocks", "8", "--parity")
        self.assertEqual((rc, d["verdict"]), (1, "CONFIRMED_REGRESSION"))
        rc, d = run_stdin(blocks(0.88, 0.88), "--blocks", "8", "--parity", "--guard")
        self.assertEqual((rc, d["verdict"]), (1, "CONFIRMED_REGRESSION"))

    def test_parity_and_blocks_contract(self):
        rc, d = run_stdin(blocks(2.0, 2.0), "--blocks", "8")
        self.assertEqual((rc, d["verdict"]), (3, "INSUFFICIENT_EVIDENCE"))
        rc, d = run_stdin("ABBA 100:a 50:b 50:a 100:a\n", "--blocks", "8", "--parity")
        self.assertEqual((rc, d["verdict"]), (1, "PARITY_MISMATCH"))
        rc, d = run_stdin(blocks(2.0, 2.0, n_abba=8, n_baab=0), "--blocks", "8", "--parity")
        self.assertEqual((rc, d["verdict"]), (3, "INSUFFICIENT_EVIDENCE"))

    def test_exact_ties_and_binomial_tails(self):
        tie = "ABBA 100:a 95:a 95:a 100:a\n" * 4 + "BAAB 95:a 100:a 100:a 95:a\n" * 4
        rc, d = run_stdin(tie, "--blocks", "8", "--parity")
        self.assertEqual((rc, d["verdict"]), (3, "INSUFFICIENT_EVIDENCE"))
        self.assertEqual(d["margin_counts"], {"above": 0, "equal": 8, "below": 0})
        rc, d = run_stdin(blocks(2.0, 2.0, n_abba=2, n_baab=2), "--blocks", "4", "--parity")
        self.assertEqual((rc, d["verdict"]), (3, "INSUFFICIENT_EVIDENCE"))
        # 2^-50 ~= 8.88e-16 > 1e-20: exact rational tail must reject.
        rc, d = run_stdin(blocks(2.0, 2.0, n_abba=25, n_baab=25), "--blocks", "50", "--parity", "--alpha", "1e-20")
        self.assertEqual((rc, d["verdict"]), (3, "INSUFFICIENT_EVIDENCE"))

    def test_invalid_numeric_domains(self):
        for bad in ("NaN", "inf", "-1", "1/2"):
            rc, d = run_stdin(blocks(2.0, 2.0), "--blocks", "8", "--parity", "--max-regress", bad)
            self.assertEqual((rc, d["verdict"]), (2, "INVALID"), bad)

    def test_cold_mode_parity_and_empty_stdout(self):
        py = sys.executable
        rc, d = run_cold(f'{py} -c "print(1)"', f'{py} -c "print(2)"', "--blocks", "5", "--parity")
        self.assertEqual((rc, d["verdict"]), (1, "PARITY_MISMATCH"))
        rc, d = run_cold(f'{py} -c "pass"', f'{py} -c "pass"', "--blocks", "5", "--parity")
        self.assertEqual((rc, d["verdict"]), (2, "INVALID"))


if __name__ == "__main__":
    unittest.main()
