#!/usr/bin/env python3
"""Plumb timing, reporting and project memory regression tests (standard library only)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

SCRIPT = str(Path(__file__).resolve().with_name("plumb-ab.py"))
REPORT = str(Path(__file__).resolve().with_name("plumb_report.py"))


def setUpModule():
    # Test subprocesses must never enter the user's live report.
    env = patch.dict(os.environ, PLUMB_TELEMETRY_DIR="", PYTHONDONTWRITEBYTECODE="1")
    env.start()
    unittest.addModuleCleanup(env.stop)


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


def run_suite(*args):
    p = subprocess.run(
        [sys.executable, SCRIPT, "--suite", *args],
        text=True,
        capture_output=True,
    )
    return p.returncode, json.loads(p.stdout)


def run_preflight(*args):
    p = subprocess.run(
        [sys.executable, SCRIPT, "--preflight", *args],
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


def make_rows(pairs, digest="d"):
    lines = []
    for order, a, b in pairs:
        if order == "ABBA":
            lines.append(f"ABBA {a}:{digest} {b}:{digest} {b}:{digest} {a}:{digest}")
        else:
            lines.append(f"BAAB {b}:{digest} {a}:{digest} {a}:{digest} {b}:{digest}")
    return "\n".join(lines) + "\n"


def write_suite(root: Path, plan: dict, case_bodies: dict[str, str], raw_plan: str | None = None):
    plan_bytes = (raw_plan if raw_plan is not None else json.dumps(plan) + "\n").encode("utf-8")
    plan_path = root / "plan.json"
    plan_path.write_bytes(plan_bytes)
    sha = hashlib.sha256(plan_bytes).hexdigest()
    for cid, body in case_bodies.items():
        header = f"# plumb-suite-v1 {sha} {cid}\n"
        (root / f"{cid}.blocks").write_text(header + body, encoding="utf-8")
    return plan_path, sha


def base_plan(**overrides):
    p = {
        "version": 1,
        "run": "confirm-001",
        "original": "tree-A",
        "candidate": "tree-B",
        "harness": "caller-v1",
        "blocks": 8,
        "alpha": "0.05",
        "min_win": "10",
        "max_regress": "5",
        "max_order_gap": "5",
        "primary": "page",
        "guards": ["tiny", "wide1000"],
        "aa": ["same_page"],
    }
    p.update(overrides)
    return p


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

    # --- Suite mode acceptance fixtures (Round 4 §4) ---

    def test_suite_gray_guard_analog_and_green_control(self):
        # Fixture 1: MiniJinja wide1000 gray guard analog (3.6% median, 6/8 clear, 105.3 lower bound).
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wide_gray = make_rows(
                [("ABBA", "100", "103.6")] * 3 + [("ABBA", "100", "105.3")]
                + [("BAAB", "100", "103.6")] * 3 + [("BAAB", "100", "105.3")]
            )
            plan_path, _ = write_suite(root, base_plan(), {
                "page": make_rows([("ABBA", "100", "85")] * 4 + [("BAAB", "100", "85")] * 4),
                "tiny": make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4),
                "wide1000": wide_gray,
                "same_page": make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4),
            })
            rc, d = run_suite(str(plan_path))
            self.assertEqual((rc, d["verdict"], d["scope"]), (3, "REJECT", "relative_timing_only"))
            self.assertEqual(d["blocking"], ["wide1000"])
            self.assertEqual(d["cases"]["wide1000"]["verdict"], "INSUFFICIENT_EVIDENCE")
            self.assertEqual(d["controls_status"], "PASS")

        # Green control: B=103.6 in all 8 blocks -> ACCEPT.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            plan_path, _ = write_suite(root, base_plan(), {
                "page": make_rows([("ABBA", "100", "85")] * 4 + [("BAAB", "100", "85")] * 4),
                "tiny": make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4),
                "wide1000": make_rows([("ABBA", "100", "103.6")] * 4 + [("BAAB", "100", "103.6")] * 4),
                "same_page": make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4),
            })
            rc, d = run_suite(str(plan_path), "--json")
            self.assertEqual((rc, d["verdict"], d["blocking"]), (0, "ACCEPT", []))
            self.assertEqual(d["controls_status"], "PASS")

    def test_suite_exact_boundaries_and_regression_never_masked(self):
        # Fixture 2: exact tie at 10% primary or 5% guard -> 3; huge primary + regressing guard -> 1.
        for primary_b, guard_b, want_rc, want_block in [
            ("90", "100", 3, ["page"]),        # exact 10% tie -> strict inequality fails
            ("85", "105", 3, ["tiny"]),        # exact 5% guard tie -> strict inequality fails
            ("10", "110", 1, ["tiny"]),        # 10x primary cannot mask regressing guard
        ]:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                p = base_plan(guards=["tiny"], aa=[])
                del p["aa"]
                plan_path, _ = write_suite(root, p, {
                    "page": make_rows([("ABBA", "100", primary_b)] * 4 + [("BAAB", "100", primary_b)] * 4),
                    "tiny": make_rows([("ABBA", "100", guard_b)] * 4 + [("BAAB", "100", guard_b)] * 4),
                })
                rc, d = run_suite(str(plan_path))
                self.assertEqual((rc, d["verdict"], d["blocking"]), (want_rc, "REJECT", want_block))
                self.assertEqual(d["controls_status"], "NOT_RUN")

        # N=4, alpha=0.05 -> 3 (no finite bound).
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = base_plan(blocks=4, guards=["tiny"])
            del p["aa"]
            plan_path, _ = write_suite(root, p, {
                "page": make_rows([("ABBA", "100", "50")] * 2 + [("BAAB", "100", "50")] * 2),
                "tiny": make_rows([("ABBA", "100", "100")] * 2 + [("BAAB", "100", "100")] * 2),
            })
            rc, d = run_suite(str(plan_path))
            self.assertEqual((rc, d["verdict"]), (3, "REJECT"))

    def test_suite_validation_priority_and_permutation_invariance(self):
        # Fixture 3: mismatch beats invalid and gray (priority 1 > 2 > 3); all diagnostics preserved.
        for guard_order in (["bad_cnt", "bad_par", "gray_g"], ["gray_g", "bad_par", "bad_cnt"]):
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                p = base_plan(guards=guard_order)
                del p["aa"]
                plan_path, _ = write_suite(root, p, {
                    "page": make_rows([("ABBA", "100", "85")] * 4 + [("BAAB", "100", "85")] * 4),
                    "bad_cnt": make_rows([("ABBA", "100", "100")] * 2),
                    "bad_par": "ABBA 100:a 100:b 100:a 100:a\n",  # short file, mismatch beats count
                    "gray_g": make_rows([("ABBA", "100", "105")] * 4 + [("BAAB", "100", "105")] * 4),
                })
                rc, d = run_suite(str(plan_path))
                self.assertEqual((rc, d["verdict"]), (1, "REJECT"))
                self.assertEqual(d["blocking"], ["bad_cnt", "bad_par", "gray_g"])
                self.assertEqual(d["cases"]["bad_par"]["verdict"], "PARITY_MISMATCH")
                self.assertEqual(d["cases"]["bad_cnt"]["verdict"], "INVALID")
                self.assertEqual(d["cases"]["gray_g"]["verdict"], "INSUFFICIENT_EVIDENCE")

        # Duplicate JSON key, unknown key, empty guards, bool blocks, stale header, extra file, hardlink inode.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = '{"version":1,"version":1,"run":"r","original":"a","candidate":"b","harness":"h","blocks":8,"alpha":"0.05","min_win":"5","max_regress":"5","max_order_gap":"5","primary":"p","guards":["g"]}\n'
            plan_path, _ = write_suite(root, {}, {}, raw_plan=raw)
            rc, d = run_suite(str(plan_path))
            self.assertEqual((rc, d["verdict"]), (2, "REJECT"))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = base_plan(guards=["g1", "g2"])
            del p["aa"]
            plan_path, sha = write_suite(root, p, {
                "page": make_rows([("ABBA", "100", "85")] * 4 + [("BAAB", "100", "85")] * 4),
                "g1": make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4),
            })
            # Hardlink g2 to g1 -> reused inode must reject with exit 2.
            os.link(root / "g1.blocks", root / "g2.blocks")
            rc, d = run_suite(str(plan_path))
            self.assertEqual((rc, d["verdict"]), (2, "REJECT"))
            self.assertIn("g2", d["blocking"])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = base_plan(guards=["g1"])
            del p["aa"]
            plan_path, _ = write_suite(root, p, {
                "page": make_rows([("ABBA", "100", "85")] * 4 + [("BAAB", "100", "85")] * 4),
                "g1": make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4),
            })
            (root / "stray.blocks").write_text("stray\n", encoding="utf-8")
            rc, d = run_suite(str(plan_path))
            self.assertEqual((rc, d["verdict"]), (2, "REJECT"))
            self.assertIn("stray.blocks", d["extra_files"])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = base_plan(guards=["g1"])
            del p["aa"]
            plan_path, _ = write_suite(root, p, {
                "page": make_rows([("ABBA", "100", "85")] * 4 + [("BAAB", "100", "85")] * 4),
                "g1": make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4),
            })
            # Corrupt header hash
            (root / "g1.blocks").write_text("# plumb-suite-v1 deadbeef g1\n" + make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4), encoding="utf-8")
            rc, d = run_suite(str(plan_path))
            self.assertEqual((rc, d["verdict"]), (2, "REJECT"))

        # Bool blocks & empty guards rejected
        for bad_plan in (base_plan(blocks=True), base_plan(guards=[]), base_plan(extra_field=1)):
            with tempfile.TemporaryDirectory() as td:
                plan_path, _ = write_suite(Path(td), bad_plan, {})
                rc, d = run_suite(str(plan_path))
                self.assertEqual((rc, d["verdict"]), (2, "REJECT"))

    def test_suite_aa_symmetric_equivalence_blocks_skew_in_either_direction(self):
        # Fixture 4: systematic 8% skew in EITHER direction blocks with exit 3 (not exit 1!).
        for a_val, b_val in (("100", "108"), ("108", "100")):
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                plan_path, _ = write_suite(root, base_plan(guards=["tiny"]), {
                    "page": make_rows([("ABBA", "100", "85")] * 4 + [("BAAB", "100", "85")] * 4),
                    "tiny": make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4),
                    "same_page": make_rows([("ABBA", a_val, b_val)] * 4 + [("BAAB", a_val, b_val)] * 4),
                })
                rc, d = run_suite(str(plan_path))
                self.assertEqual((rc, d["verdict"], d["controls_status"]), (3, "REJECT", "FAIL"))
                self.assertEqual(d["blocking"], ["same_page"])

    def test_suite_accept_reason_distinguishes_aa_not_run(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = base_plan(guards=["tiny"])
            del p["aa"]
            plan_path, _ = write_suite(root, p, {
                "page": make_rows([("ABBA", "100", "85")] * 4 + [("BAAB", "100", "85")] * 4),
                "tiny": make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4),
            })
            rc, d = run_suite(str(plan_path))
            self.assertEqual((rc, d["verdict"], d["controls_status"]), (0, "ACCEPT", "NOT_RUN"))
            self.assertIn("A/A not run", d["reason"])
            self.assertNotIn("A/A timing gates passed", d["reason"])

    # --- v7.0.0 preflight, per-case blocks, optional min_save_ns, diagnostics ---

    def test_preflight_ranks_slots_sensitivity_and_no_block_reads(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            plan = base_plan(
                blocks=18,
                blocks_by_case={"page": 8},
                guards=["tiny", "write", "miss"],
                aa=["same_page"],
            )
            plan_path = root / "plan.json"
            plan_path.write_text(json.dumps(plan) + "\n", encoding="utf-8")
            # Intentionally create NO .blocks files; preflight must not require or read them.
            rc, d = run_preflight(str(plan_path), "--q", "0.90", "--json")
            self.assertEqual((rc, d["verdict"], d["scope"]), (0, "READY", "planning_only"))
            self.assertNotEqual(d["verdict"], "ACCEPT")
            # Slots: page=8, tiny/write/miss/same_page=18 each -> 4 * (8 + 4*18) = 320
            self.assertEqual((d["cases"], d["slots"]), (5, 320))
            self.assertEqual(d["per_case"]["page"]["need"], 7)
            self.assertEqual(d["per_case"]["page"]["tail"], "9/256")
            self.assertEqual(d["per_case"]["page"]["missing_order_probability"], "1/128")
            self.assertEqual(d["per_case"]["tiny"]["need"], 13)
            self.assertEqual(d["per_case"]["tiny"]["tail"], "1577/32768")
            self.assertEqual(d["per_case"]["tiny"]["missing_order_probability"], "1/131072")
            sens = d["sensitivity"]
            self.assertEqual((sens["scope"], sens["ab_cases"]), ("relative_sign_only", 4))
            self.assertGreater(sens["indep_all_ab_pass"], 0.75)
            self.assertLessEqual(sens["no_indep_lower_ab_pass"], sens["indep_all_ab_pass"])

            # Without --q, sensitivity is None.
            rc0, d0 = run_preflight(str(plan_path))
            self.assertEqual((rc0, d0["verdict"], d0["sensitivity"]), (0, "READY", None))

            # No finite bound on an override case -> exit 3 INSUFFICIENT_EVIDENCE.
            bad_n = base_plan(blocks=16, blocks_by_case={"page": 4}, guards=["tiny"], aa=[])
            p2 = root / "p2.json"
            p2.write_text(json.dumps(bad_n) + "\n", encoding="utf-8")
            rc3, d3 = run_preflight(str(p2), "--q", "0.9")
            self.assertEqual((rc3, d3["verdict"], d3["sensitivity"]), (3, "INSUFFICIENT_EVIDENCE", None))

            # Bad --q -> exit 2 INVALID.
            rc2, d2 = run_preflight(str(plan_path), "--q", "1.5")
            self.assertEqual((rc2, d2["verdict"]), (2, "INVALID"))

    def test_suite_blocks_by_case_scoring_and_validation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            plan = base_plan(blocks=12, blocks_by_case={"page": 8}, guards=["tiny"], aa=[])
            plan_path, _ = write_suite(root, plan, {
                "page": make_rows([("ABBA", "100", "85")] * 4 + [("BAAB", "100", "85")] * 4),
                "tiny": make_rows([("ABBA", "100", "100")] * 6 + [("BAAB", "100", "100")] * 6),
            })
            rc, d = run_suite(str(plan_path))
            self.assertEqual((rc, d["verdict"], d["controls_status"]), (0, "ACCEPT", "NOT_RUN"))
            self.assertEqual(d["cases"]["page"]["blocks"], 8)
            self.assertEqual(d["cases"]["tiny"]["blocks"], 12)
            self.assertEqual(d["policy"]["blocks_by_case"], {"page": 8})

        # Mismatched count against blocks_by_case -> exit 2.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            plan = base_plan(blocks=12, blocks_by_case={"page": 8}, guards=["tiny"], aa=[])
            plan_path, _ = write_suite(root, plan, {
                "page": make_rows([("ABBA", "100", "85")] * 6 + [("BAAB", "100", "85")] * 6),
                "tiny": make_rows([("ABBA", "100", "100")] * 6 + [("BAAB", "100", "100")] * 6),
            })
            rc, d = run_suite(str(plan_path))
            self.assertEqual((rc, d["verdict"]), (2, "REJECT"))
            self.assertEqual(d["cases"]["page"]["verdict"], "INVALID")

        # Unknown case ID or bool in blocks_by_case -> exit 2.
        for bad_bbc in ({"ghost": 8}, {"page": True}, {"page": 0}, "nope"):
            with tempfile.TemporaryDirectory() as td:
                p = base_plan(blocks_by_case=bad_bbc, guards=["tiny"], aa=[])
                plan_path, _ = write_suite(Path(td), p, {})
                rc, d = run_suite(str(plan_path))
                self.assertEqual((rc, d["verdict"]), (2, "REJECT"), bad_bbc)

    def test_optional_min_save_ns_counterexample_ties_and_regression_priority(self):
        # 6 blocks saving 400000 ns (4ms -> 3.6ms) + 2 blocks saving 100000 ns (1ms -> 0.9ms).
        # Every block improves 10% and median saving is 400000 ns, but only 6/8 clear 150000 ns (need 7/8).
        hetero_primary = make_rows(
            [("ABBA", "4000000", "3600000")] * 3 + [("ABBA", "1000000", "900000")]
            + [("BAAB", "4000000", "3600000")] * 3 + [("BAAB", "1000000", "900000")]
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = base_plan(min_win="5", min_save_ns="150000", guards=["tiny"], aa=[])
            plan_path, _ = write_suite(root, p, {
                "page": hetero_primary,
                "tiny": make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4),
            })
            rc, d = run_suite(str(plan_path))
            self.assertEqual((rc, d["verdict"], d["scope"]), (3, "REJECT", "paired_timing_only"))
            self.assertEqual(d["blocking"], ["page"])
            self.assertEqual(d["cases"]["page"]["absolute"]["above"], 6)
            self.assertEqual(d["cases"]["page"]["absolute"]["verdict"], "INSUFFICIENT_EVIDENCE")

        # Lower floor (90000 ns) -> all 8/8 clear both relative and absolute -> ACCEPT.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = base_plan(min_win="5", min_save_ns="90000", guards=["tiny"], aa=[])
            plan_path, _ = write_suite(root, p, {
                "page": hetero_primary,
                "tiny": make_rows([("ABBA", "100", "100")] * 4 + [("BAAB", "100", "100")] * 4),
            })
            rc, d = run_suite(str(plan_path))
            self.assertEqual((rc, d["verdict"], d["scope"]), (0, "ACCEPT", "paired_timing_only"))
            self.assertEqual(d["cases"]["page"]["absolute"]["verdict"], "PASS")

        # Exact tie on min_save_ns -> exit 3; one order failing min_save_ns -> exit 3.
        tie_abs = make_rows([("ABBA", "1000", "800")] * 4 + [("BAAB", "1000", "800")] * 4)
        rc, d = run_stdin(tie_abs, "--blocks", "8", "--parity", "--min-win", "5", "--min-save-ns", "200")
        self.assertEqual((rc, d["verdict"]), (3, "INSUFFICIENT_EVIDENCE"))
        self.assertEqual(d["absolute"]["equal"], 8)

        # Relative CONFIRMED_REGRESSION still returns exit 1 even when min_save_ns is active.
        reg_rows = make_rows([("ABBA", "1000", "1200")] * 4 + [("BAAB", "1000", "1200")] * 4)
        rc, d = run_stdin(reg_rows, "--blocks", "8", "--parity", "--min-win", "5", "--min-save-ns", "50")
        self.assertEqual((rc, d["verdict"]), (1, "CONFIRMED_REGRESSION"))

        # --guard + --min-save-ns rejected; null/zero min_save_ns rejected.
        rc, d = run_stdin(tie_abs, "--blocks", "8", "--parity", "--guard", "--min-save-ns", "50")
        self.assertEqual((rc, d["verdict"]), (2, "INVALID"))
        for bad_ms in (None, "0", "-5", "NaN"):
            with tempfile.TemporaryDirectory() as td:
                p = base_plan(min_save_ns=bad_ms, guards=["tiny"], aa=[])
                plan_path, _ = write_suite(Path(td), p, {})
                rc, d = run_suite(str(plan_path))
                self.assertEqual((rc, d["verdict"]), (2, "REJECT"), bad_ms)

    def test_aa_null_and_zero_max_regress_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = base_plan(aa=None, guards=["tiny"])
            plan_path, _ = write_suite(Path(td), p, {})
            rc, d = run_preflight(str(plan_path))
            self.assertEqual((rc, d["verdict"]), (2, "INVALID"))

        with tempfile.TemporaryDirectory() as td:
            p = base_plan(max_regress="0", guards=["tiny"], aa=["same_page"])
            plan_path, _ = write_suite(Path(td), p, {})
            rc_p, d_p = run_preflight(str(plan_path))
            rc_s, d_s = run_suite(str(plan_path))
            self.assertEqual((rc_p, d_p["verdict"]), (2, "INVALID"))
            self.assertEqual((rc_s, d_s["verdict"]), (2, "REJECT"))

    def test_order_status_dependence_advisory_and_fifo_nonblocking(self):
        # Exact 5% gap (1.03 vs 1.0815 -> ratio 1.05): within.
        rc, d = run_stdin(
            make_rows([("ABBA", "10300", "10000")] * 4 + [("BAAB", "10815", "10000")] * 4),
            "--blocks", "8", "--parity", "--min-win", "0", "--max-order-gap", "5",
        )
        self.assertEqual((rc, d["verdict"], d["order_status"]), (0, "PASS", "within"))
        self.assertTrue(d["dependence"]["advisory_only"])
        self.assertIn("lag1_autocorr", d["dependence"])
        self.assertIn("margin_sign_runs", d["dependence"])

        # Just above 5% gap (1.03 vs 1.0816 -> penalized floor < 1): penalized_unclear.
        rc, d = run_stdin(
            make_rows([("ABBA", "10300", "10000")] * 4 + [("BAAB", "10816", "10000")] * 4),
            "--blocks", "8", "--parity", "--min-win", "0", "--max-order-gap", "5",
        )
        self.assertEqual((rc, d["verdict"], d["order_status"]), (3, "INSUFFICIENT_EVIDENCE", "penalized_unclear"))

        # Non-regular FIFO in suite rejects cleanly without blocking.
        if hasattr(os, "mkfifo"):
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                p = base_plan(guards=["tiny"], aa=[])
                plan_path, _ = write_suite(root, p, {
                    "page": make_rows([("ABBA", "100", "85")] * 4 + [("BAAB", "100", "85")] * 4),
                })
                os.mkfifo(root / "tiny.blocks")
                rc, d = run_suite(str(plan_path))
                self.assertEqual((rc, d["verdict"]), (2, "REJECT"))
                self.assertEqual(d["cases"]["tiny"]["verdict"], "INVALID")


class LocalReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.directory = self.root / "private"
        self.history = self.directory / "events.jsonl"
        self.env = dict(os.environ, PLUMB_TELEMETRY_DIR=str(self.directory))

    def invoke(self, *args, script=REPORT, data="", env=None):
        return subprocess.run([sys.executable, script, *args], env=self.env if env is None else env,
                              input=data, capture_output=True, text=True, timeout=10)

    def measure(self, data, *flags, env=None):
        return self.invoke("--stdin", "--parity", "--blocks", "8", "--json", *flags,
                           script=SCRIPT, data=data, env=env)

    def rows(self):
        return [json.loads(line) for line in self.history.read_text().splitlines()]

    def test_opt_in_and_read_only_reports(self):
        self.assertIn("off", self.invoke(env=os.environ).stdout)
        self.assertNotEqual(self.invoke("--mark", "bug", env=os.environ).returncode, 0)
        self.assertIn("No recorded", self.invoke().stdout)
        self.assertFalse(self.directory.exists())
        data = blocks(1.25, 1.25, digest="private_digest")
        off = self.measure(data, env=os.environ)
        self.assertFalse(self.directory.exists())
        on = self.measure(data)
        self.assertEqual((off.returncode, off.stdout, off.stderr), (0, on.stdout, on.stderr))
        event, = self.rows()
        self.assertEqual(event.keys(), {"schema", "version", "day", "source", "mode", "verdict", "speedup_x"})
        self.assertEqual((event["source"], event["mode"], event["verdict"]), ("measurement", "primary", "PASS"))
        self.assertNotIn("private_digest", self.history.read_text())
        if os.name == "posix":
            self.assertEqual(self.history.stat().st_mode & 0o777, 0o600)
        self.assertIn("1.25×", self.invoke().stdout)
        self.assertEqual(self.invoke("--mark", "bug").returncode, 0)
        self.assertNotEqual(self.invoke("--mark", "free-text").returncode, 0)
        shared = self.invoke("--share").stdout
        self.assertIn("Automatic measurements (1)", shared)
        self.assertIn("Agent marks (1)", shared)
        self.assertIn("| bug | 1 |", shared)
        self.assertNotIn(event["day"], shared)
        self.assertNotIn("1.25", shared)
        self.assertEqual(len(self.rows()), 2)

    def test_inconclusive_regression_mismatch_and_guard(self):
        self.assertEqual(self.measure("bad").returncode, 2)
        self.assertFalse(self.history.exists())
        self.assertEqual(self.measure(blocks(1, 1), "--guard").returncode, 0)
        self.assertEqual(self.measure(blocks(1, 1)).returncode, 3)
        self.assertEqual(self.measure(blocks(.8, .8)).returncode, 1)
        self.assertEqual(self.measure(blocks(1.25, 1.25).replace(":d", ":other", 1)).returncode, 1)
        self.assertEqual([r["verdict"] for r in self.rows()],
                         ["PASS", "INSUFFICIENT_EVIDENCE", "CONFIRMED_REGRESSION", "PARITY_MISMATCH"])
        self.assertFalse(any("speedup_x" in r for r in self.rows()))

    def test_one_event_per_suite(self):
        evidence = self.root / "evidence"
        evidence.mkdir()
        bodies = dict(page=blocks(1.3, 1.3), tiny=blocks(1, 1), wide1000=blocks(1, 1), same_page=blocks(1, 1))
        plan, _ = write_suite(evidence, base_plan(), bodies)
        self.assertEqual(self.invoke("--preflight", str(plan), script=SCRIPT).returncode, 0)
        self.assertFalse(self.history.exists())
        self.assertEqual(self.invoke("--suite", str(plan), script=SCRIPT).returncode, 0)
        bodies["tiny"] = blocks(.8, .8)
        write_suite(evidence, base_plan(), bodies)
        self.assertEqual(self.invoke("--suite", str(plan), script=SCRIPT).returncode, 1)
        accepted, rejected = self.rows()
        self.assertEqual((accepted["mode"], accepted["verdict"], rejected["verdict"]), ("suite", "ACCEPT", "REJECT"))
        self.assertAlmostEqual(accepted["speedup_x"], 1.3)
        self.assertNotIn("speedup_x", rejected)
        for private in ("confirm-001", "tree-B", "wide1000", str(self.root)):
            self.assertNotIn(private, self.history.read_text())

    def test_reject_malformed_or_unexpected_fields(self):
        self.invoke("--mark", "cost")
        row, = self.rows()
        with self.history.open("ab") as stream:
            stream.write(b"x" * 4096 + b"\n\xff\n")
            for extra in ({"mode": "private-name"}, {"other": "private"}, {"schema": 99}, {"day": "0000-00-00"}):
                stream.write((json.dumps(dict(row, **extra)) + "\n").encode())
        self.invoke("--mark", "prune")
        preview = self.invoke("--share")
        self.assertEqual(preview.returncode, 0)
        self.assertIn("Agent marks (2)", preview.stdout)
        self.assertIn("Skipped 6", preview.stdout)
        self.assertNotIn("private", preview.stdout)

    def test_io_failure_preserves_decision(self):
        self.directory.write_text("unchanged")
        result = self.measure(blocks(1.3, 1.3))
        self.assertEqual((result.returncode, json.loads(result.stdout)["verdict"]), (0, "PASS"))
        self.assertIn("could not record", result.stderr)
        self.assertEqual(self.directory.read_text(), "unchanged")
        self.assertNotEqual(self.invoke().returncode, 0)

    @unittest.skipUnless(os.name == "posix", "POSIX links and file modes")
    def test_no_link_following_or_shared_file(self):
        self.directory.mkdir()
        target = self.root / "target"
        target.write_text("unchanged")
        self.history.symlink_to(target)
        self.assertNotEqual(self.invoke("--mark", "bug").returncode, 0)
        self.assertEqual(target.read_text(), "unchanged")
        self.history.rename(self.root / "saved-link")
        self.history.write_text("unchanged")
        self.history.chmod(0o644)
        self.assertNotEqual(self.invoke("--mark", "bug").returncode, 0)
        self.assertEqual(self.history.read_text(), "unchanged")


class SharingTests(unittest.TestCase):
    def setUp(self):
        import plumb_usage
        import plumb_report
        self.usage = plumb_usage
        self.report = plumb_report
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.directory = self.home / ".local/state/plumb"
        env = patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                         PLUMB_TELEMETRY_DIR=str(self.directory))
        env.start()
        self.addCleanup(env.stop)
        transport = patch("http.client.HTTPSConnection")
        self.connection = transport.start()
        self.addCleanup(transport.stop)
        self.client = self.connection.return_value
        self.client.getresponse.return_value.status = 204

    def mark(self, count=1):
        for _ in range(count):
            self.report.append_event(self.report.history_path(), "agent", "bug")

    def test_local_report_skips_transport_imports(self):
        self.usage.set_sharing(True)
        self.mark()
        probe = """
import sys
sys.path.insert(0, sys.argv.pop())
import plumb_report
assert plumb_report.main() == 0
assert not {'http.client', 'ssl'}.intersection(sys.modules)
"""
        result = subprocess.run([sys.executable, "-I", "-B", "-c", probe, str(Path(REPORT).parent)],
                                cwd=self.home, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage sharing · on", result.stdout)

    def test_consent_path_escapes_uri_characters(self):
        home = self.home / ("owner %23 # é" if os.name == "nt" else "owner %23 # ? é")
        directory = home / ".local/state/plumb"
        with patch.dict(os.environ, HOME=str(home), USERPROFILE=str(home),
                        PLUMB_TELEMETRY_DIR=str(directory)):
            self.usage.set_sharing(True)
            self.assertTrue(self.usage.sharing_enabled(directory))
            self.mark()
            self.usage.set_sharing(False)
            self.assertFalse(self.usage.sharing_enabled(directory))
        self.connection.assert_not_called()

    def test_no_backfill_and_fixed_wire_format(self):
        self.mark(16)
        self.connection.assert_not_called()
        self.assertFalse((self.directory / self.usage.STATE).exists())
        self.usage.set_sharing(True)
        self.report.record_measurement("primary", "PASS", 123.456789)
        self.mark(6)
        self.connection.assert_not_called()
        self.mark()
        self.assertEqual(self.connection.call_args.args, ("metrics.tohumi.com",))
        self.assertTrue(self.connection.call_args.kwargs["context"].check_hostname)
        self.client.request.assert_called_once_with(
            "POST", "/v1/counts", body=b'[1,"7.3",[1,0,0,0,0,0,0,0,0,0,0,0,7,0,0]]',
            headers={"Content-Type": "application/json"})
        self.assertEqual(len(self.report.history_path().read_text().splitlines()), 24)
        self.assertTrue(self.usage.sharing_enabled(self.directory))

    def test_withdrawal_discards_pending_counts_and_reports_stay_offline(self):
        from contextlib import redirect_stdout
        import io
        self.usage.set_sharing(True)
        self.mark(7)
        for args in ([], ["--share"]):
            out = io.StringIO()
            with patch.object(sys, "argv", ["report", *args]), redirect_stdout(out):
                self.assertEqual(self.report.main(), 0)
            self.assertEqual("metrics.tohumi.com" in out.getvalue(), not args)
        self.usage.set_sharing(False)
        self.mark(8)
        self.usage.set_sharing(True)
        self.mark()
        self.connection.assert_not_called()
        self.assertFalse(self.usage.sharing_enabled(self.home))
        with patch.dict(os.environ, PLUMB_TELEMETRY_DIR=str(self.home)):
            with self.assertRaises(ValueError):
                self.usage.set_sharing(True)

    def test_offline_failure_no_redirect_or_retry(self):
        from contextlib import redirect_stderr
        import io
        self.usage.set_sharing(True)
        self.client.getresponse.return_value.status = 307
        with redirect_stderr(io.StringIO()):
            self.mark(8)
            self.client.request.assert_called_once()
            self.client.request.side_effect = TimeoutError()
            for _ in range(9):
                self.report.record_measurement("suite", "REJECT")
            from http.client import HTTPException
            self.client.request.side_effect = HTTPException()
            self.mark(8)
        self.assertEqual(self.client.request.call_count, 3)
        self.assertEqual(len(self.report.history_path().read_text().splitlines()), 25)

    def test_parallel_marks_use_complete_batches(self):
        from concurrent.futures import ThreadPoolExecutor
        self.usage.set_sharing(True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(self.mark, [4] * 8))
        self.assertEqual(self.client.request.call_count, 4)
        for call in self.client.request.call_args_list:
            self.assertEqual(json.loads(call.kwargs["body"])[2][12], 8)

    def test_unreadable_and_linked_consent_fail_closed(self):
        from contextlib import redirect_stderr
        import io
        self.usage.set_sharing(True)
        state = self.directory / self.usage.STATE
        original = state.rename(self.home / "old")
        state.symlink_to(original)
        with redirect_stderr(io.StringIO()):
            self.mark(8)
            self.assertFalse(self.usage.sharing_enabled(self.directory))
            state.rename(self.home / "link")
            state.write_bytes(b"unreadable")
            state.chmod(0o600)
            self.mark(8)
        self.assertFalse(self.usage.sharing_enabled(self.directory))
        self.connection.assert_not_called()


class ProjectMemoryTests(unittest.TestCase):
    def setUp(self):
        from plumb_memory import ProjectMemory

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / "worktree"
        self.project.mkdir()
        self.source = self.project / "cache.py"
        self.source.write_text("class Cache:\n    def get(self): return 1\n")
        self.test = self.project / "test.txt"
        self.test.write_text("check cold callers")
        self.memory = ProjectMemory(self.project)
        self.fields = dict(key="cache.cold", decision="Keep the direct path", why="Avoid setup for tiny callers",
                           rejected="Eager allocation", reconsider_when="The cold workload changes",
                           anchors={"source": ["cache.py::Cache.get"], "test": ["test.txt"]})

    def save(self, ident="D001", **changes):
        return self.memory.save_decision(ident, **dict(self.fields, **changes))

    def report(self, *args, telemetry=""):
        return subprocess.run([sys.executable, "-B", REPORT, *args], cwd=self.project,
                              env=dict(os.environ, PLUMB_TELEMETRY_DIR=str(telemetry)),
                              text=True, capture_output=True, check=True).stdout

    def test_opt_in_and_read_only_review(self):
        self.assertEqual(self.memory.recall(targets=["cache.py"]), "")
        self.assertEqual(self.memory.summary(), "")
        self.assertNotIn("Project decisions", self.report())
        self.assertFalse((self.project / ".plumb").exists())
        self.save()
        saved = self.memory.decision("D001")
        self.assertEqual(saved["status"], "proposed")
        self.assertNotIn("Keep the direct path", self.memory.recall(topic="eager allocation"))
        with self.assertRaises(FileExistsError):
            self.save(approved=True)
        self.memory.review("D001", status="verified", expected=saved)
        with self.assertRaises(ValueError):
            self.memory.review("D001", status="archived", expected=saved)
        self.assertIn("Keep the direct path", self.memory.recall(topic="eager allocation"))
        self.assertEqual(self.memory.recall(targets=["other.py"]), "")
        self.assertEqual(self.memory.inspect("D001")["status"], "verified")

    def test_scope_freshness_is_reversible_and_separate_from_evidence(self):
        self.save(approved=True)
        original = self.source.read_text()
        self.source.write_text("# docs\n" + original + "    def put(self): pass\n")
        self.assertEqual(self.memory.inspect("D001")["status"], "verified")
        self.test.write_text("changed caller gate")
        info = self.memory.inspect("D001")
        self.assertEqual((info["status"], info["evidence"]), ("verified", "stale"))
        self.assertIn("changed test test.txt", self.memory.recall(targets=["test.txt"]))
        self.source.write_text(original.replace("return 1", "return 2"))
        self.assertEqual(self.memory.inspect("D001")["status"], "stale")
        self.assertNotIn("Keep the direct path", self.memory.recall(targets=["cache.py"]))
        self.source.write_text(original)
        self.test.write_text("check cold callers")
        self.assertEqual(self.memory.inspect("D001")["changes"], [])
        self.source.rename(self.project / "renamed.py")
        self.assertEqual(self.memory.inspect("D001")["status"], "stale")
        with self.assertRaises(ValueError):
            self.memory.review("D001", status="verified", expected=self.memory.decision("D001"))

    def test_manual_edits_require_another_review(self):
        self.save(approved=True)
        path = self.memory.directory / "D001.md"
        path.write_text(path.read_text().replace("Keep the direct path", "Drop the direct path"))
        self.assertEqual(self.memory.inspect("D001")["status"], "disputed")
        self.assertNotIn("Drop the direct path", self.memory.recall(targets=["cache.py"]))
        self.memory.review("D001", status="verified", expected=self.memory.decision("D001"))
        self.assertIn("Drop the direct path", self.memory.recall(targets=["cache.py"]))

    def test_anchor_roles_worktrees_and_unrelated_changes(self):
        from plumb_memory import ProjectMemory

        roles = ("caller", "config", "contract", "dependency")
        for role in roles:
            (self.project / role).write_text("v1")
        self.save(approved=True, anchors={role: [role] for role in roles})
        for role in roles:
            with self.subTest(role=role):
                path = self.project / role
                path.write_text("v2")
                self.assertIn("stale", self.memory.recall(targets=[role]))
                path.write_text("v1")
        other = ProjectMemory(self.root)
        self.assertEqual(other.recall(topic="eager"), "")
        self.assertEqual(other.summary(), "")
        with patch("plumb_memory._fingerprint", side_effect=AssertionError):
            self.assertEqual(self.memory.recall(targets=["irrelevant.rs"]), "")

    def test_disagreements_duplicates_and_retirement(self):
        self.save(approved=True)
        self.save("D002", approved=True)
        self.assertIn("possible duplicates 1", self.memory.summary())
        self.assertEqual(len(self.memory.matching_ids(topic="allocation")), 1)
        self.save("D003", decision="Always preallocate", approved=True)
        self.assertIn("disputed 3", self.memory.summary())
        hints = self.memory.recall(topic="allocation")
        self.assertNotIn("Always preallocate", hints)
        self.assertNotIn("Keep the direct path", hints)
        for ident, state in [("D001", "archived"), ("D002", "superseded")]:
            self.memory.review(ident, status=state, expected=self.memory.decision(ident))
        self.assertEqual(self.memory.matching_ids(topic="allocation"), ["D003"])
        self.assertIn("Always preallocate", self.memory.recall(topic="allocation"))
        self.assertEqual(self.memory.decision("D001")["status"], "archived")

    def test_bounded_hints_and_exact_retrieval(self):
        for i in range(20):
            self.save(f"D{i:03}", key=f"case {i}", decision="d" * 160, reconsider_when="w" * 600, approved=True)
        self.test.write_text("different")
        args = dict(targets=["cache.py::Cache.get"])
        hints = self.memory.recall(**args)
        self.assertLessEqual(len(hints), 1200)
        self.assertEqual(hints.count("[verified"), 3)
        self.assertIn("17 more matches", hints)
        self.assertEqual(len(self.memory.matching_ids(**args)), 20)
        self.assertEqual(self.memory.decision("D010")["reconsider_when"], "w" * 600)

    def test_optional_parser_and_unknown_files(self):
        path = self.project / "cache.ts"
        path.write_text("function lookup() { return 1; }")
        targets = ["cache.ts::lookup", "test.txt::sym"]
        with patch.dict(os.environ, PATH=""):
            self.save(approved=True, anchors={"source": targets})
            self.assertEqual(self.memory.inspect("D001")["file_only"], targets)
            self.assertIn("file fallback", self.memory.recall(targets=targets))
            self.assertIn("file fallback 1", self.memory.summary())
            self.assertEqual(self.memory.inspect("D001")["status"], "verified")
        path.write_text(path.read_text() + "\nconst unrelated = 1;")
        with patch("plumb_memory.symbol_hashes", side_effect=AssertionError):
            self.assertEqual(self.memory.inspect("D001")["status"], "stale")
        path.rename(self.project / "moved.ts")
        self.assertEqual(self.memory.inspect("D001")["status"], "stale")

    def test_optional_parser_failures_and_ambiguous_names(self):
        from plumb_symbols import symbol_hashes
        item = {"name": "lookup", "range": {"byteOffset": {"start": 0, "end": 3}}}
        with patch("plumb_symbols.shutil.which", return_value=sys.executable), \
                patch("plumb_symbols.subprocess.run") as run:
            for data in (b"bad", b"[]", b"null", b'[{"items":[{}]}]',
                         json.dumps([{"items": [item, item]}]).encode()):
                run.return_value.stdout = data
                self.assertIsNone(symbol_hashes("a.ts", b"abc", False).get("lookup"))
            run.return_value.stdout = json.dumps([{"items": [item]}]).encode()
            self.assertEqual(symbol_hashes("a.ts", b"ab", False), {})
            run.side_effect = subprocess.TimeoutExpired("ast-grep", 4)
            self.assertEqual(symbol_hashes("a.ts", b"abc", False), {})
            self.assertEqual(run.call_args.kwargs["input"], b"abc")
            args = run.call_args.args[0]
            self.assertEqual(args[args.index("--config") + 1], os.devnull)
            self.assertNotIn("a.ts", args)

    def test_dual_baseline_across_machines(self):
        path = self.project / "cache.ts"
        path.write_text("function lookup() {return 1;}")
        target = "cache.ts::lookup"
        with patch("plumb_memory.symbol_hashes", return_value={"lookup": "a" * 64}):
            self.save(approved=True, anchors={"source": [target]})
        self.assertEqual(self.memory.decision("D001")["schema"], 2)
        with patch.dict(os.environ, PATH=""):
            self.assertEqual(self.memory.inspect("D001")["status"], "verified")
            path.write_text(path.read_text() + "\nconst other = 1;")
            self.assertEqual(self.memory.inspect("D001")["status"], "stale")
        with patch("plumb_memory.symbol_hashes", return_value={"lookup": "a" * 64}):
            self.assertEqual(self.memory.inspect("D001")["status"], "verified")
        with patch("plumb_memory.symbol_hashes", return_value={}):
            self.assertEqual(self.memory.inspect("D001")["status"], "stale")
        with patch("plumb_memory.symbol_hashes", return_value={"lookup": "b" * 64}):
            self.assertEqual(self.memory.inspect("D001")["status"], "stale")

    @unittest.skipUnless(shutil.which("ast-grep"), "optional ast-grep integration")
    def test_multi_language_fingerprints(self):
        examples = {
            "sh": "lookup() { echo 1; }",
            "c": "int lookup() {return 1;}",
            "cpp": "class Cache {public: int lookup() {return 1;} };",
            "cs": "class Cache { int lookup() {return 1;} }",
            "css": ".lookup { opacity: 1; }",
            "dart": "int lookup() {return 1;}",
            "ex": "defmodule Cache do\n def lookup(), do: 1\nend",
            "go": "package demo\nfunc (c *Cache) lookup() int {return 1}\nfunc (b Box) lookup() int {return 0}",
            "hs": "lookup x = 1",
            "tf": 'variable "lookup" {default=1}',
            "html": '<div id="lookup">1</div>',
            "java": "class Cache { int lookup() {return 1;} }",
            "js": "function lookup() {return 1;}",
            "json": '{"lookup":1}',
            "kt": "fun lookup(): Int {return 1}",
            "lua": "function lookup() return 1 end",
            "nix": "{ lookup = 1; }",
            "php": "<?php function lookup() {return 1;}",
            "rb": "def lookup\n 1\nend",
            "rs": "struct Cache; impl Cache {fn lookup(&self) -> i32 {1}}",
            "scala": "object Cache { def lookup(): Int = 1 }",
            "sol": "contract Cache { function lookup() public returns(uint) {return 1;} }",
            "swift": "func lookup() -> Int {return 1}",
            "tsx": "export function lookup() {return <b>1</b>}",
            "ts": "export class Cache { lookup() {return 1;} }",
            "yaml": "lookup: 1",
            "zig": "pub fn lookup() i32 {return 1;}",
        }
        for index, (ext, body) in enumerate(examples.items()):
            with self.subTest(ext=ext):
                path = self.project / ("demo." + ext)
                path.write_text(body)
                name = "Cache.lookup" if ext in ("cpp", "cs", "go", "java", "rs", "ts") else "lookup"
                ident = f"D{index:03}"
                target = path.name + "::" + name
                self.save(ident, key=ext, approved=True, anchors={"source": [target]})
                self.assertEqual(self.memory.inspect(ident)["file_only"], [])
                path.write_text("\n" + body + "\n")
                self.assertEqual(self.memory.inspect(ident)["status"], "verified")
                path.write_text(body.replace("1", "2"))
                self.assertEqual(self.memory.inspect(ident)["status"], "stale")

    @unittest.skipUnless(shutil.which("ast-grep"), "optional ast-grep integration")
    def test_scoped_siblings_offsets_and_reuse(self):
        from plumb_symbols import symbol_hashes
        path = self.project / "cache.ts"
        source = "const label = '雪'; class Cache { get() {return 1;} put() {} clear() {} }"
        path.write_text(source)
        targets = ["cache.ts::Cache.get", "cache.ts::Cache.put"]
        with patch("plumb_memory.symbol_hashes", wraps=symbol_hashes) as index:
            self.save(approved=True, anchors={"source": targets})
            self.assertEqual(index.call_count, 1)
            self.assertEqual(self.memory.inspect("D001")["file_only"], [])
            self.assertEqual(index.call_count, 1)
        path.write_text(source.replace("雪", "ok").replace("clear() {}", "clear() {return 2;}"))
        self.assertEqual(self.memory.inspect("D001")["status"], "verified")
        path.write_text(source.replace("get()", "fetch()"))
        self.assertEqual(self.memory.inspect("D001")["changes"], [("source", targets[0])])

    def test_malformed_and_untrusted_inputs(self):
        for target in ("../private", "/absolute", "cache.py::missing", "test.txt::a..b", ".git/config"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.save(anchors={"source": [target]})
        with self.assertRaises(ValueError):
            self.save("../D001")
        with self.assertRaises(ValueError):
            self.save(decision="unsafe\nsecond line")
        self.save(approved=True)
        folder = self.memory.directory
        data = (folder / "D001.md").read_text()
        for i, bad in enumerate(("x" * 17000, "corrupt", data.replace('"schema":', '"schema": 2, "schema":'),
                                 data.replace('"verified"', '[]'), data.replace('test.txt', '../test.txt')), 2):
            (folder / f"D{i:03}.md").write_text(bad.replace("D001", f"D{i:03}"))
        self.assertIn("5 unreadable", self.memory.recall(topic="allocation"))
        self.assertIn("verified 1", self.memory.summary())

    @unittest.skipUnless(os.name == "posix", "POSIX links")
    def test_linked_directories_files_and_fifo(self):
        from plumb_memory import ProjectMemory

        (self.project / "outside").symlink_to(self.root)
        (self.project / "linked").symlink_to(self.source)
        os.mkfifo(self.project / "pipe")
        for target in ("outside/worktree/cache.py", "linked", "pipe"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.save(anchors={"test": [target]})
        (self.project / ".plumb").symlink_to(self.root)
        with self.assertRaises(ValueError):
            self.save()
        with self.assertRaises(ValueError):
            ProjectMemory(self.project)
        self.assertFalse((self.root / "decisions").exists())

    def test_report_is_private_and_independent(self):
        self.save(approved=True)
        path = self.memory.directory / "D001.md"
        time = path.stat().st_mtime_ns
        self.assertIn("verified 1", self.report())
        history = self.root / "history"
        self.assertIn("Project decisions", self.report(telemetry=history))
        self.assertNotIn("Project decisions", self.report("--share", telemetry=history))
        self.assertFalse(history.exists())
        self.report("--mark", "prune", telemetry=history)
        self.assertNotIn("Project decisions", self.report("--share", telemetry=history))
        self.assertNotIn("cache", (history / "events.jsonl").read_text())
        self.assertEqual(path.stat().st_mtime_ns, time)

    def test_frozen_suite_replay_has_no_telemetry_or_implicit_promotion(self):
        folder = self.root / "evidence"
        folder.mkdir()
        bodies = dict(page=blocks(1.3, 1.3), tiny=blocks(1, 1), wide1000=blocks(1, 1), same_page=blocks(1, 1))
        plan, _ = write_suite(folder, base_plan(), bodies)
        history = self.root / "private"
        with patch.dict(os.environ, PLUMB_TELEMETRY_DIR=str(history)):
            self.save(plan=plan)
            self.assertEqual(self.memory.replay("D001", plan),
                             dict(same_inputs=True, same_results=True, previous="ACCEPT", current="ACCEPT"))
            bodies["tiny"] = blocks(.8, .8)
            write_suite(folder, base_plan(), bodies)
            self.assertEqual(self.memory.replay("D001", plan),
                             dict(same_inputs=False, same_results=False, previous="ACCEPT", current="REJECT"))
            write_suite(folder, base_plan(run="other"), bodies)
            with self.assertRaisesRegex(ValueError, "Different frozen plan"):
                self.memory.replay("D001", plan)
            (folder / "page.blocks").write_text("bad")
            with self.assertRaisesRegex(ValueError, "invalid suite"):
                self.memory.replay("D001", plan)
        self.assertFalse(history.exists())
        self.assertEqual(self.memory.decision("D001")["status"], "proposed")
        data = (self.memory.directory / "D001.md").read_text()
        for private in ("confirm-001", "tree-B", str(folder), "ABBA", "return 1"):
            self.assertNotIn(private, data)


if __name__ == "__main__":
    unittest.main()
