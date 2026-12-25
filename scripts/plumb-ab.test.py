#!/usr/bin/env python3
"""Self-contained regression suite for scripts/plumb-ab.py (standard library only)."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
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


if __name__ == "__main__":
    unittest.main()
