from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import json  # noqa: E402
import tempfile  # noqa: E402
from unittest import mock  # noqa: E402

import verify_claim_verdicts as vcv  # noqa: E402
from verify_claim_verdicts import (  # noqa: E402
    LEGACY_CONSTITUTIONAL,
    audit,
    canonical_claim_counts,
    coverage_findings,
    coverage_warnings,
    public_claim_counts,
    verification_claim_counts,
)


class ClaimVerdictTest(unittest.TestCase):
    def test_existing_claim_audits_use_only_shared_codes(self) -> None:
        counts, errors = audit()
        self.assertEqual(errors, [])
        self.assertEqual(set(counts), {
            "bike-blue-ticket", "bukatsu-chiiki", "constitutional-amendment", "consumption-tax-cut",
            "elderly-license-revocation", "fukushuto", "koshitsu-tenpakai", "school-nickname-ban",
            "henoko-student-accident", "ai-copyright", "rental-restoration",
            "nuclear-submarine", "proportional-seat-reduction", "defense-funding",
        })
        self.assertEqual(sum(counts.values()), 90)

    def test_every_published_claim_audit_is_monitored(self) -> None:
        published = {
            path.stem for path in (ROOT / "data/public/themes").glob("*.json")
            if json.loads(path.read_text(encoding="utf-8")).get("claim_verification", {}).get("claims")
        }
        self.assertEqual(set(vcv.SOURCES), published)

    def test_ai_coverage_threshold_and_dashboard_delivery(self) -> None:
        # 実際の登録一覧を使う。生成AIを監視対象から落とすと必ず失敗する。
        from admin_dashboard import actions, render
        import datetime as dt

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = {"claim_verification": {"checked_on": "2026-09-19"},
                       "collection_period": {"end": "2026-09-19"}}
            for theme in vcv.SOURCES:
                (root / f"{theme}.json").write_text(json.dumps(payload), encoding="utf-8")
            for end, expected_days in (("2026-10-18", None), ("2026-10-19", 30),
                                       ("2026-10-27", 38), ("2026-09-19", None)):
                payload["collection_period"]["end"] = end
                (root / "ai-copyright.json").write_text(json.dumps(payload), encoding="utf-8")
                with self.subTest(end=end), mock.patch.object(
                    vcv, "public_path", lambda theme: root / f"{theme}.json"
                ):
                    findings = coverage_findings()
                    self.assertEqual(len(findings), 0 if expected_days is None else 1)
                    if expected_days is not None:
                        title = f"ai-copyright: クレーム監査（主張の事実確認）が{expected_days}日遅れています"
                        self.assertEqual(findings[0]["title"], title)
                        self.assertIn("2026-09-19", findings[0]["detail"])
                        self.assertIn(end, findings[0]["detail"])
                        data = {"today": dt.date(2026, 10, 31), "themes": [], "x_posts": [],
                                "data_updates": [], "live_cache": {}}
                        self.assertIn(title, render._anomalies(actions.anomalies(data)))

    def test_post_counts_agree_across_all_three_files(self) -> None:
        # ページは data/{theme}_claim_posts.json、公開JSONは data/verification/ を読む。
        # 片方だけ更新すると同じサイトの2か所で違う数字が出る。
        for theme in ("bike-blue-ticket", "bukatsu-chiiki", "constitutional-amendment", "koshitsu-tenpakai"):
            canon = canonical_claim_counts(theme)
            self.assertTrue(canon, theme)
            self.assertEqual(verification_claim_counts(theme), canon, theme)
            self.assertEqual(public_claim_counts(theme), canon, theme)

    def test_coverage_warning_fires_when_reading_falls_behind(self) -> None:
        # 定期更新は母数を機械が数え直すが、主張ごとの件数は人が読んだ時点で止まる。
        # 3か所突き合わせは3つとも同じ確定データ由来のためこのズレを見つけられない。
        # 現在のデータ状態に依存しないよう、作った入力で挙動だけを固定する。
        def theme_json(checked_on: str, period_end: str) -> dict:
            return {
                "claim_verification": {"checked_on": checked_on},
                "collection_period": {"start": "2026-06-27", "end": period_end},
            }

        cases = {
            "behind": (theme_json("2026-08-16", "2026-08-24"), True),
            "caught-up": (theme_json("2026-09-02", "2026-09-02"), False),
            "no-checked-on": ({"claim_verification": {"checked_on": None},
                              "collection_period": {"end": "2026-09-02"}}, False),
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, (payload, _) in cases.items():
                (root / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")
            with mock.patch.object(vcv, "SOURCES", {name: ("", "") for name in cases}), \
                 mock.patch.object(vcv, "public_path", lambda theme: root / f"{theme}.json"):
                warned = {line.split(":")[0] for line in coverage_warnings()}
        self.assertEqual(warned, {name for name, (_, expected) in cases.items() if expected})

    def test_coverage_findings_only_include_themes_over_threshold(self) -> None:
        # ダッシュボードに常時警告状態を作らないよう、COVERAGE_WARN_DAYS(30日)未満は
        # coverage_warnings()には出ても coverage_findings()には出さない（課題99）。
        def theme_json(checked_on: str, period_end: str) -> dict:
            return {
                "claim_verification": {"checked_on": checked_on},
                "collection_period": {"start": "2026-06-27", "end": period_end},
            }

        cases = {
            "just-under": (theme_json("2026-08-01", "2026-08-30"), False),  # 29日
            "at-threshold": (theme_json("2026-08-01", "2026-08-31"), True),  # 30日ちょうど
            "over": (theme_json("2026-08-01", "2026-09-15"), True),  # 45日
            "caught-up": (theme_json("2026-09-02", "2026-09-02"), False),
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, (payload, _) in cases.items():
                (root / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")
            with mock.patch.object(vcv, "SOURCES", {name: ("", "") for name in cases}), \
                 mock.patch.object(vcv, "public_path", lambda theme: root / f"{theme}.json"):
                findings = coverage_findings()
        found_themes = {f["title"].split(":")[0] for f in findings}
        self.assertEqual(found_themes, {name for name, (_, expected) in cases.items() if expected})
        for finding in findings:
            self.assertEqual(finding["tone"], "warn")
            self.assertIn("課題99", finding["detail"])

    def test_coverage_warnings_never_change_the_exit_code(self) -> None:
        # 読み直す範囲はオーナー判断のため、警告で止めない。止める判断は課題54の残課題。
        _, errors = audit()
        self.assertEqual(errors, [])
        for line in coverage_warnings():
            self.assertIn(line.split(":")[0], vcv.SOURCES)

    def test_constitutional_legacy_labels_map_to_shared_codes(self) -> None:
        self.assertEqual(LEGACY_CONSTITUTIONAL, {
            "原典にある": "fact",
            "原典とずれる": "gap",
            "原典にたどり着けず": "miss",
        })


if __name__ == "__main__":
    unittest.main()
