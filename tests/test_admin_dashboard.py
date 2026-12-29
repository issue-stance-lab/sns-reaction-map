"""管理画面ビルダーの検査。

守りたいのは3点。
  1. 実際のリポジトリの中身で最後まで組み上がること（落ちない）
  2. 出力が公開物に混ざらないこと（docs/ の外・robots で拒否・Git 管理外）
  3. content/x/posts.md の実績記録を取りこぼさないこと
"""

import datetime as dt
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from admin_dashboard import actions, collect, render  # noqa: E402


TODAY = dt.date(2026, 8, 10)


def build_data(today: dt.date = TODAY) -> dict:
    data = {
        "today": today,
        "built_at": dt.datetime(2026, 8, 10, 9, 0),
        "company": collect.collect_company(today),
        "themes": collect.collect_themes(today),
        "kpi": collect.collect_kpi(),
        "x_posts": collect.collect_x_posts(),
        "commits": collect.collect_commits(20),
        "data_updates": collect.collect_data_updates(),
        "tasks": collect.collect_tasks(),
        "health": collect.collect_source_health(today),
        "live": None,
        "sample_files": collect.collect_sample_files(),
        "primary_research": collect.collect_primary_research(today),
    }
    data["next"] = actions.next_action(data)
    data["post_breakdown"] = actions.post_breakdown(data["x_posts"], today)
    data["anomalies"] = actions.anomalies(data)
    data["executive_brief"] = actions.executive_brief(data)
    return data


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build_data()
        cls.html = render.render(cls.data)

    def test_all_sections_render(self):
        for anchor, _ in render.NAV:
            self.assertIn(f'id="{anchor}"', self.html, f"{anchor} セクションが出ていない")

    def test_no_unrendered_placeholders(self):
        self.assertNotIn("None", self.html)
        self.assertNotIn("{'", self.html)

    def test_marked_noindex_and_self_contained(self):
        self.assertIn('name="robots" content="noindex,nofollow"', self.html)
        # 外部CDNに依存しない（オフラインでも開ける）
        self.assertNotRegex(self.html, r'<(script|link)[^>]+(src|href)="https?://')

    def test_every_theme_appears(self):
        for theme in self.data["themes"]:
            self.assertIn(theme["title"], self.html)

    def test_ceo_home_uses_company_ledgers(self):
        self.assertIn("会社の北極星", self.html)
        self.assertIn(self.data["company"]["north_star"], self.html)
        self.assertIn("今日の経営報告", self.html)
        self.assertIn("月次収支", self.html)


class CompanyLedgerTests(unittest.TestCase):
    def test_company_ledgers_are_collected(self):
        company = collect.collect_company(dt.date(2026, 8, 27))
        self.assertIn("もう一つの正義", company["north_star"])
        self.assertEqual(len(company["milestones"]), 3)
        self.assertEqual(len(company["departments"]), 6)
        self.assertTrue(company["handoffs"])

    def test_completed_note_approval_is_not_pending(self):
        company = collect.collect_company(dt.date(2026, 8, 27))
        summaries = [item["summary"] for item in company["pending_approvals"]]
        self.assertNotIn("note『部活動の地域移行』第2回を公開する", summaries)
        # 別案件（例: 消費税の表示変更）の承認待ちまで禁止しない。
        self.assertNotIn("CEO承認待ち: note『部活動の地域移行』第2回を公開する",
                         [item["title"] for item in company["alerts"] if item["kind"] == "approval"])

    def test_completed_handoffs_are_not_shown_as_active_work(self):
        html = render.render(build_data(dt.date(2026, 9, 1)))
        self.assertNotIn("note-bukatsu-2-publication ・ 期日", html)
        self.assertNotIn("note-bukatsu-3-draft ・ 期日", html)

    def test_published_note_handoffs_are_completed(self):
        company = collect.collect_company(dt.date(2026, 9, 1))
        handoffs = {item["id"]: item for item in company["handoffs"]}
        self.assertEqual(handoffs["note-bukatsu-2-publication"]["status"], "completed")
        self.assertEqual(handoffs["note-bukatsu-3-draft"]["status"], "completed")

    def test_unknown_costs_are_not_treated_as_zero(self):
        finance = collect.collect_company(dt.date(2026, 8, 27))["current_finance"]
        self.assertEqual(finance["cost_total"], 0)
        self.assertIsNone(finance["profit"])
        self.assertIn("ai", finance["unknown_costs"])

    def test_overdue_handoff_is_an_alert(self):
        company = collect.collect_company(dt.date(2026, 8, 28))
        self.assertTrue(any(item["kind"] == "deadline" for item in company["alerts"]))

    def test_handoff_schedule_is_normalized_for_calendar(self):
        company = collect.collect_company(dt.date(2026, 8, 31))
        migration = next(item for item in company["handoffs"] if item["id"] == "custom-domain-migration")
        self.assertEqual([event["date"] for event in migration["schedule"]], [
            dt.date(2026, 9, 7), dt.date(2026, 9, 14), dt.date(2026, 9, 21), dt.date(2026, 9, 28)
        ])

    def test_handoff_schedule_appears_in_calendar(self):
        html = render.render(build_data(dt.date(2026, 8, 31)))
        self.assertIn("確認・Search Consoleのインデックス確認（課題55・1回目）", html)
        self.assertIn("確認・Search Consoleのインデックス確認（課題55・4回目）", html)

    def test_daily_report_has_exactly_four_lines(self):
        report = actions.executive_brief(build_data(dt.date(2026, 8, 27)))
        self.assertEqual([item["key"] for item in report], ["yesterday", "today", "problem", "approval"])
        self.assertTrue(all(item["text"] for item in report))


class AlertTests(unittest.TestCase):
    @staticmethod
    def _data(today: dt.date, last_run: dt.date | None, post_date: dt.date) -> dict:
        return {
            "today": today,
            "themes": [],
            "kpi": {
                "snapshots": [],
                "recurring": [
                    {"key": "x-posting", "last_run": last_run},
                ],
            },
            "x_posts": [{"date": post_date}],
            "health": [],
            "live": None,
        }

    def test_x_alert_uses_candidate_check_not_latest_post(self):
        data = self._data(
            today=dt.date(2026, 8, 14),
            last_run=dt.date(2026, 8, 10),
            post_date=dt.date(2026, 8, 14),
        )
        html = render.section_alerts(data)
        self.assertIn("X の候補確認が 4 日前で止まっています", html)
        self.assertNotIn("毎日1〜3件", html)

    def test_fresh_candidate_check_allows_no_recent_posts(self):
        data = self._data(
            today=dt.date(2026, 8, 14),
            last_run=dt.date(2026, 8, 14),
            post_date=dt.date(2026, 8, 1),
        )
        html = render.section_alerts(data)
        self.assertNotIn("X の候補確認", html)
        self.assertNotIn("X の投稿記録", html)

    def test_missing_candidate_check_date_is_reported(self):
        data = self._data(
            today=dt.date(2026, 8, 14),
            last_run=None,
            post_date=dt.date(2026, 8, 14),
        )
        html = render.section_alerts(data)
        self.assertIn("X の候補確認日が記録されていません", html)


class RecurringStallTests(unittest.TestCase):
    """x-posting 以外の recurring 項目(課題83)。stale_after_days を設定したものだけが
    汎用チェックの対象になり、設定していないものは(候補なし見送り可などの事情があるため)
    何日空いても警告が出ないことを確認する。"""

    @staticmethod
    def _data(today: dt.date, recurring: list[dict]) -> dict:
        return {
            "today": today,
            "themes": [],
            "kpi": {"snapshots": [], "recurring": recurring},
            "x_posts": [],
            "health": [],
            "live": None,
        }

    def test_stale_item_with_threshold_is_reported(self):
        # 実際に起きた事例: x-profile の last_run が2026-07-09のまま74日間止まっていた。
        data = self._data(
            today=dt.date(2026, 9, 21),
            recurring=[{
                "key": "x-profile",
                "title": "Xプロフィール・固定ポスト改善",
                "cadence": "weekly",
                "last_run": dt.date(2026, 7, 9),
                "stale_after_days": 10,
            }],
        )
        html = render.section_alerts(data)
        self.assertIn("Xプロフィール・固定ポスト改善 が 74 日前で止まっています", html)

    def test_fresh_item_with_threshold_is_not_reported(self):
        data = self._data(
            today=dt.date(2026, 9, 21),
            recurring=[{
                "key": "x-profile",
                "title": "Xプロフィール・固定ポスト改善",
                "cadence": "weekly",
                "last_run": dt.date(2026, 9, 16),
                "stale_after_days": 10,
            }],
        )
        html = render.section_alerts(data)
        self.assertNotIn("止まっています", html)

    def test_missing_last_run_with_threshold_is_reported(self):
        data = self._data(
            today=dt.date(2026, 9, 21),
            recurring=[{
                "key": "gsc-review",
                "title": "Search Console 確認とタイトル改善候補の抽出",
                "cadence": "weekly",
                "last_run": None,
                "stale_after_days": 10,
            }],
        )
        html = render.section_alerts(data)
        self.assertIn("Search Console 確認とタイトル改善候補の抽出 の実施記録がありません", html)

    def test_item_without_threshold_is_never_reported(self):
        # note-posting は「候補なしは見送り可」で単純な日数超過が遅れと言えないため、
        # stale_after_days を設定しない運用(課題83)。何日空いても対象外のままであること。
        data = self._data(
            today=dt.date(2026, 9, 21),
            recurring=[{
                "key": "note-posting",
                "title": "note 記事の執筆・公開",
                "cadence": "3日に1本を目安(候補なしは見送り可)",
                "last_run": dt.date(2026, 7, 1),
            }],
        )
        html = render.section_alerts(data)
        self.assertNotIn("note 記事の執筆・公開", html)


class MeasurementStallTests(unittest.TestCase):
    """定期タスクが黙って止まったことに気づけるか。

    2026-07-09 に止まった daily-growth-loop は45日間オフのまま誰も気づかなかった。
    後継の x-daily-measure / x-weekly-review で同じことが起きないよう、
    **タスクの登録状態ではなく「結果が滞っているか」**で警告を出す。
    タスクの生死を見ると「動いてはいるが毎回失敗している」を見逃す。
    """

    @staticmethod
    def _data(today: dt.date, measurement: dict) -> dict:
        return {
            "today": today,
            "themes": [],
            "kpi": {"snapshots": [], "recurring": []},
            "x_posts": [],
            "health": [],
            "live": None,
            "x_measurement": measurement,
        }

    def test_overdue_measurements_are_reported(self):
        html = render.section_alerts(self._data(
            dt.date(2026, 8, 23),
            {
                "error": None,
                "review_latest": dt.date(2026, 8, 23),
                "overdue": [
                    {"url": "https://x.com/sns_hannou_ma/status/1", "target": "@example",
                     "kind": "リプライ", "age_hours": 61.0, "timing": "overdue"},
                    {"url": "https://x.com/sns_hannou_ma/status/2", "target": "@other",
                     "kind": "リプライ", "age_hours": 30.0, "timing": "overdue"},
                ],
            },
        ))
        self.assertIn("X投稿の表示回数が 2 件未計測です", html)
        self.assertIn("61 時間経過", html)
        self.assertIn("x-daily-measure", html)

    def test_no_overdue_means_no_measurement_alert(self):
        html = render.section_alerts(self._data(
            dt.date(2026, 8, 23),
            {"error": None, "review_latest": dt.date(2026, 8, 23), "overdue": []},
        ))
        self.assertNotIn("未計測です", html)

    def test_weekly_review_never_written_is_reported(self):
        html = render.section_alerts(self._data(
            dt.date(2026, 8, 23),
            {"error": None, "review_latest": None, "overdue": []},
        ))
        self.assertIn("X週次レビューがまだ1件も記録されていません", html)

    def test_stale_weekly_review_is_reported(self):
        html = render.section_alerts(self._data(
            dt.date(2026, 8, 23),
            {"error": None, "review_latest": dt.date(2026, 8, 1), "overdue": []},
        ))
        self.assertIn("X週次レビューが 22 日前で止まっています", html)

    def test_collector_failure_does_not_hide_the_problem(self):
        """集計に失敗したときに黙って「異常なし」に見せない。"""
        html = render.section_alerts(self._data(
            dt.date(2026, 8, 23),
            {"error": "boom", "review_latest": None, "overdue": []},
        ))
        self.assertIn("X の計測状況を集計できませんでした", html)

    def test_collector_reads_the_real_repository(self):
        result = collect.collect_x_measurement(
            dt.datetime(2026, 8, 23, 20, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))
        )
        self.assertIsNone(result["error"], result["error"])
        self.assertIsInstance(result["overdue"], list)
        for item in result["overdue"]:
            self.assertNotEqual(item["timing"], "waiting")


class PrimaryResearchStallTests(unittest.TestCase):
    """一次資料メモ（quality/research/*-primary-sources.md）の再確認が滞っていないかの検査。

    `.claude/skills/primary-research/SKILL.md` で定めた「テーマごとに周期で再確認する」
    運用を、他の定例作業と同じく「結果の滞り」で検知できるようにする。
    """

    @staticmethod
    def _data(today: dt.date, primary_research: dict) -> dict:
        return {
            "today": today,
            "themes": [],
            "kpi": {"snapshots": [], "recurring": []},
            "x_posts": [],
            "health": [],
            "live": None,
            "primary_research": primary_research,
        }

    def test_overdue_theme_is_reported(self):
        html = render.section_alerts(self._data(
            dt.date(2026, 9, 1),
            {
                "available": True,
                "themes": [
                    {
                        "key": "koshitsu-tenpakai",
                        "title": "皇室典範",
                        "last_verified": dt.date(2026, 5, 1),
                        "cadence_days": 90,
                        "age_days": 123,
                        "overdue_by": 33,
                        "note": "",
                    }
                ],
            },
        ))
        self.assertIn("皇室典範 の一次資料メモが再確認予定を 33 日過ぎています", html)
        self.assertIn("primary-research/SKILL.md", html)

    def test_theme_within_cadence_is_not_reported(self):
        html = render.section_alerts(self._data(
            dt.date(2026, 9, 1),
            {
                "available": True,
                "themes": [
                    {
                        "key": "ai-copyright",
                        "title": "AIと著作権",
                        "last_verified": dt.date(2026, 8, 20),
                        "cadence_days": 90,
                        "age_days": 12,
                        "overdue_by": -78,
                        "note": "",
                    }
                ],
            },
        ))
        self.assertNotIn("一次資料メモが再確認予定を", html)

    def test_never_verified_theme_is_reported(self):
        html = render.section_alerts(self._data(
            dt.date(2026, 9, 1),
            {
                "available": True,
                "themes": [
                    {
                        "key": "school-nickname-ban",
                        "title": "あだ名禁止",
                        "last_verified": None,
                        "cadence_days": 90,
                        "age_days": None,
                        "overdue_by": None,
                        "note": "",
                    }
                ],
            },
        ))
        self.assertIn("あだ名禁止 の一次資料メモがまだ確認されていません", html)

    def test_missing_status_file_reports_nothing(self):
        """まだ status.yaml が無い（task/primary-research 未マージ）ときは、遅れ扱いにしない。"""
        html = render.section_alerts(self._data(dt.date(2026, 9, 1), {"available": False, "themes": []}))
        self.assertNotIn("一次資料メモ", html)

    def test_collector_reads_the_real_repository(self):
        result = collect.collect_primary_research(dt.date(2026, 9, 1))
        self.assertIn("available", result)
        self.assertIsInstance(result["themes"], list)


class ThemeScheduleTests(unittest.TestCase):
    def test_days_until_deadline_is_signed(self):
        themes = collect.collect_themes(TODAY)
        self.assertTrue(themes, "THEMES.yaml が読めていない")
        for theme in themes:
            if theme["collect_at"]:
                self.assertEqual(theme["collect_in"], (theme["collect_at"] - TODAY).days)

    def test_sorted_by_nearest_deadline(self):
        pending = [t["collect_in"] for t in collect.collect_themes(TODAY) if t["collect_in"] is not None]
        self.assertEqual(pending, sorted(pending))

    def test_update_mode_is_translated(self):
        for theme in collect.collect_themes(TODAY):
            self.assertIn(theme["update_mode_label"], {"自動", "準自動", "手動", "不明"})


class XPostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.posts = collect.collect_x_posts()
        cls.source = (ROOT / "content/x/posts.md").read_text(encoding="utf-8")

    def test_every_result_section_is_captured(self):
        """『◯◯実績 YYYY-MM-DD』の見出しが1つでも欠けたら気づけるようにする。"""
        dates = {m.group(1) for m in re.finditer(r"^##\s+.+?実績\s+(\d{4}-\d{2}-\d{2})", self.source, re.M)}
        captured = {p["date"].isoformat() for p in self.posts}
        self.assertEqual(dates - captured, set(), "実績の節を取りこぼしている")

    def test_reply_tables_expand_to_one_row_each(self):
        replies = [p for p in self.posts if p["kind"] == "リプライ"]
        self.assertGreater(len(replies), 20, "リプライ表が1件も展開できていない")
        self.assertTrue(any(p["parent_views"] for p in replies), "元投稿views を1件も読めていない")

    def test_views_suffix_is_expanded(self):
        self.assertEqual(collect._parse_views("923K"), 923_000)
        self.assertEqual(collect._parse_views("1.2M"), 1_200_000)
        self.assertEqual(collect._parse_views("10"), 10)
        self.assertIsNone(collect._parse_views("—"))

    def test_views_accept_comma_man_bold_and_trailing_note(self):
        """実際に content/x/posts.md に現れる表記をすべて読めること。

        いずれか1つでも読めないと、その投稿は「表示回数なし」として静かに
        集計から落ちる。2026-08-06〜08-10 が5日ぶん消えていたのがこれ。
        """
        self.assertEqual(collect._parse_views("4,916（8/8 18:50時点）"), 4_916)
        self.assertEqual(collect._parse_views("2.5万（8/8 18:35時点）"), 25_000)
        self.assertEqual(collect._parse_views("1,368K"), 1_368_000)
        self.assertEqual(collect._parse_views("**101**"), 101)
        self.assertEqual(collect._parse_views("10**"), 10)

    def test_provisional_and_missing_views_are_distinguished(self):
        """投稿直後の暫定値を実測と混ぜない。8/8は 4→51、2→37 と10倍以上動いた。"""
        self.assertEqual(collect._views_status("4（投稿7分後）"), "provisional")
        self.assertEqual(collect._views_status("2（投稿直後）"), "provisional")
        self.assertEqual(collect._views_status("未計測（投稿直後）"), "missing")
        self.assertEqual(collect._views_status("未取得"), "missing")
        self.assertEqual(collect._views_status(""), "missing")
        self.assertEqual(collect._views_status("**101**"), "measured")
        # 注記が旧状態に言及していても、本計測なら実測として扱う
        self.assertEqual(collect._views_status("**74**（8/10計測。旧記録は「未取得」）"), "measured")
        self.assertEqual(collect._views_status("**51**（8/10計測。旧記録の「4」は投稿7分後の暫定値）"), "measured")

    def test_parent_and_own_views_are_separate_fields(self):
        """元投稿の表示回数と自分の到達を1つの数値に混ぜない。

        混ぜていたために「30日で7.6M」が自分のリーチとして GROWTH.yaml に
        記録され、PV 90 と比較して「変換できていない」という誤った所見になった。
        """
        row = next(p for p in self.posts if p["target"].startswith("@bunshun_online"))
        self.assertEqual(row["parent_views"], 11_070)
        self.assertEqual(row["own_views"], 642)
        self.assertEqual(row["own_views_status"], "measured")

    def test_new_two_column_tables_are_not_dropped(self):
        """『元投稿views ｜ 自リプライ表示』形式の表が空扱いにならないこと。"""
        rows = collect._table_rows(
            [
                "| # | リプライ先 | テーマ | タイプ | 元投稿views | 自リプライ表示 | 元投稿の返信数 |",
                "|---|---|---|---|---|---|---|",
                "| 1 | @a（x） | t | URLなし | 11,070 | **642** | 4 |",
                "| 2 | @b（y） | t | URLなし | 3,623 | 未計測（投稿直後） | 3 |",
            ],
            "テスト",
        )
        self.assertEqual(len(rows), 2, "2列形式の表が1行ずつに展開されていない")
        self.assertEqual(rows[0]["自リプライ表示"], "**642**")

    def test_unknown_view_column_raises_instead_of_dropping(self):
        """表示回数の列名を変えたら、黙って捨てずに落ちること。

        これが無かったため、2026-08-06 の見出し変更に誰も気づかないまま
        既存テストが通り続け、実測値が5日ぶんダッシュボードから消えていた。
        """
        with self.assertRaises(ValueError) as ctx:
            collect._table_rows(
                [
                    "| # | リプライ先 | テーマ | インプレッション数 |",
                    "|---|---|---|---|",
                    "| 1 | @a（x） | t | 100 |",
                ],
                "リプライ実績 2026-09-01",
            )
        self.assertIn("インプレッション数", str(ctx.exception))
        self.assertIn("リプライ実績 2026-09-01", str(ctx.exception))

    def test_non_post_tables_are_ignored_without_raising(self):
        """実績節に混ざるGA4の参照元表などは投稿表として扱わない。"""
        rows = collect._table_rows(
            [
                "| 参照元 / メディア | セッション | エンゲージメント率 |",
                "|---|---|---|",
                "| t.co / referral | 3 | 33.3% |",
            ],
            "通常ポスト実績 2026-08-01",
        )
        self.assertEqual(rows, [])

    def test_measured_own_views_are_recorded_for_every_recent_day(self):
        """8/6〜8/10 の実測値がすべて拾えていること（欠けたら0本になる日が出る）。"""
        measured = {
            p["date"].isoformat()
            for p in self.posts
            if p["own_views_status"] == "measured" and p["own_views"] is not None
        }
        for day in ("2026-08-06", "2026-08-07", "2026-08-08", "2026-08-09", "2026-08-10"):
            self.assertIn(day, measured, f"{day} の自リプライ表示が1件も読めていない")

    def test_conversation_follow_is_collected_as_own_post(self):
        follow = next(
            p for p in self.posts
            if p["kind"] == "会話フォロー" and p["date"] == dt.date(2026, 8, 9)
        )
        self.assertIn("FPXLej8w7O61326", follow["target"])
        self.assertEqual(follow["own_views_status"], "measured")
        self.assertEqual(follow["own_views"], 8)

    def test_has_url_is_derived_from_type_column(self):
        self.assertFalse(collect._has_url("URLなし・tokoso画像付き", "リプライ"))
        self.assertTrue(collect._has_url("型C（反対側の最も強い論拠）", "流入投稿（URL付き）"))

    def test_posts_are_newest_first(self):
        dates = [p["date"] for p in self.posts]
        self.assertEqual(dates, sorted(dates, reverse=True))


class NextActionTests(unittest.TestCase):
    """「次の一手」とコマンド組み立て。3つの不変条件を固定する。

    どれも実際に事故った、あるいは事故りうる箇所なので、
    ここが落ちたら実装ではなくテストの前提を疑うこと。
    """

    @classmethod
    def setUpClass(cls):
        cls.themes = collect.collect_themes(TODAY)
        cls.by_key = {theme["key"]: theme for theme in cls.themes}

    def _adapter_theme(self) -> dict:
        for theme in self.themes:
            if theme["update_mode"] == "adapter":
                return theme
        self.skipTest("adapter のテーマが THEMES.yaml に無い")

    def test_date_is_the_run_day_not_the_scheduled_day(self):
        """--date は実行日。予定日を渡すと次回更新日がずれて更新が静かに止まる。"""
        theme = self._adapter_theme()
        run_day = TODAY + dt.timedelta(days=3)
        block = actions.command_block(theme, run_day, promote=False)
        self.assertIn("--date 2026-08-13", block["script"])
        if theme["collect_at"] and theme["collect_at"] != run_day:
            self.assertNotIn(f"--date {theme['collect_at']:%Y-%m-%d}", block["script"])

    def test_commands_start_by_making_a_worktree(self):
        """共有ツリーでの実行を促さない（OPERATIONS.md ⓪）。"""
        theme = self._adapter_theme()
        block = actions.command_block(theme, TODAY, promote=False)
        self.assertTrue(
            block["script"].startswith("git worktree add "),
            f"1行目が worktree の作成になっていない: {block['script'].splitlines()[0]}",
        )

    def test_promote_is_offered_only_for_adapter_themes(self):
        for theme in self.themes:
            block = actions.command_block(theme, TODAY, promote=True)
            if theme["update_mode"] == "adapter":
                self.assertIsNotNone(block, f"{theme['key']} は公開まで進められるはず")
                self.assertIn("--promote", block["script"])
            else:
                self.assertIsNone(block, f"{theme['key']} に --promote を出してはいけない")

    def test_collect_only_command_has_no_promote(self):
        theme = self._adapter_theme()
        self.assertNotIn("--promote", actions.command_block(theme, TODAY, promote=False)["script"])

    def test_backup_destination_matches_the_canonical_location(self):
        theme = self._adapter_theme()
        self.assertIn(f"--backup-dest {collect.backup_root()}", actions.command_block(theme, TODAY, promote=False)["script"])

    def test_next_action_returns_at_most_one(self):
        """予定が何件あっても、示すのは1件だけ。"""
        data = build_data()
        action = data["next"]
        if action is None:
            self.skipTest("この日に予定が無い")
        self.assertIsInstance(action["title"], str)
        self.assertLessEqual(len(action["blocks"]), 2, "収集だけ / 公開まで の2つを超えている")

    def test_overdue_theme_is_chosen_first(self):
        """期限超過があれば、今日明日の予定より先に出す。"""
        future = max(t["collect_at"] for t in self.themes if t["collect_at"]) + dt.timedelta(days=1)
        data = build_data(future)
        action = data["next"]
        self.assertIsNotNone(action, "全テーマ超過なのに次の一手が出ていない")
        self.assertEqual(action["kind"], "refresh")
        self.assertIn("過ぎています", action["why"])

    def test_same_day_collect_and_refresh_are_one_item(self):
        """収集と公開更新が同じ日なら1件にまとめる（--promote は収集も行うため）。"""
        items = actions.due_items(self.themes, TODAY, within=60)
        seen = set()
        for item in items:
            key = (item["theme"]["key"], item["date"])
            self.assertNotIn(key, seen, f"{item['theme']['key']} の {item['date']} が2行に割れている")
            seen.add(key)

    def test_pending_wave_is_shown_as_finish_publication_not_new_collection(self):
        """収集済み・未公開の回があるテーマは「新しく集めず公開まで」と出す（2026-09-25〜）。"""
        day = TODAY - dt.timedelta(days=1)
        theme = {
            "key": "topic", "title": "Topic", "collect_at": day, "refresh_at": day,
            "collect_in": -1, "refresh_in": -1, "pending_wave": day,
        }
        items = actions.due_items([theme], TODAY)
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["promote"])
        self.assertIn("新しく集めない", items[0]["kind"])

    def test_pending_measurements_skip_today_and_old_posts(self):
        """当日は測る時期ではなく、8日以上前は追いかけない。"""
        posts = [
            {"date": TODAY, "own_views_status": "missing"},
            {"date": TODAY - dt.timedelta(days=2), "own_views_status": "provisional"},
            {"date": TODAY - dt.timedelta(days=2), "own_views_status": "measured"},
            {"date": TODAY - dt.timedelta(days=30), "own_views_status": "missing"},
        ]
        pending = actions.pending_measurements(posts, TODAY)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["own_views_status"], "provisional")

    def test_readiness_flags_the_shared_worktree(self):
        """共有ツリーで作ったときは「作業用コピー: 未作成」になること。"""
        main = actions.main_worktree()
        if main is None:
            self.skipTest("git の情報が読めない")
        checks = actions.readiness(None, root=main)
        worktree_check = next(c for c in checks if c["name"].startswith("作業用コピー"))
        self.assertIs(worktree_check["ok"], False)


class PostBreakdownTests(unittest.TestCase):
    """X投稿の型別まとめ。少ない実測を根拠に見せないことを固定する。"""

    def _post(self, **kwargs):
        base = {
            "date": TODAY,
            "kind": "リプライ",
            "own_views": 100,
            "own_views_status": "measured",
            "parent_views": 10_000,
            "has_url": False,
        }
        base.update(kwargs)
        return base

    def test_group_with_few_measurements_is_marked_reference_only(self):
        axes = actions.post_breakdown([self._post(), self._post()], TODAY)
        for axis in axes:
            for row in axis["rows"]:
                self.assertTrue(row["reference_only"], f'{row["group"]} が参考値になっていない')

    def test_three_measurements_are_enough_to_be_a_real_number(self):
        axes = actions.post_breakdown([self._post() for _ in range(3)], TODAY)
        reply = next(r for r in axes[2]["rows"] if r["group"] == "リプライ")
        self.assertFalse(reply["reference_only"])
        self.assertEqual(reply["measured"], 3)

    def test_provisional_views_are_excluded_from_the_numbers(self):
        posts = [self._post(), self._post(own_views_status="provisional", own_views=9999)]
        axes = actions.post_breakdown(posts, TODAY)
        reply = next(r for r in axes[2]["rows"] if r["group"] == "リプライ")
        self.assertEqual(reply["posts"], 2)
        self.assertEqual(reply["measured"], 1, "暫定値が集計に入っている")
        self.assertEqual(reply["views_max"], 100)

    def test_reach_and_views_are_both_reported(self):
        """到達率だけ見て「良い」と判断できないよう、必ず両方を返す。"""
        axes = actions.post_breakdown([self._post(own_views=5, parent_views=100) for _ in range(3)], TODAY)
        row = axes[0]["rows"][0]
        self.assertEqual(row["reach_median"], 5.0)
        self.assertEqual(row["views_median"], 5)

    def test_parent_bands_are_bucketed_by_size(self):
        self.assertEqual(actions.parent_band(None), "記録なし")
        self.assertEqual(actions.parent_band(999), "〜1千")
        self.assertEqual(actions.parent_band(1_000), "1千〜1万")
        self.assertEqual(actions.parent_band(50_000), "1万〜10万")
        self.assertEqual(actions.parent_band(2_000_000), "10万〜")

    def test_old_posts_are_out_of_scope(self):
        old = self._post(date=TODAY - dt.timedelta(days=90))
        axes = actions.post_breakdown([old], TODAY, days=60)
        self.assertEqual(sum(len(axis["rows"]) for axis in axes), 0)


class AnomalyTests(unittest.TestCase):
    """気になる変化。多く出しすぎると読まれなくなるので、鳴る条件を固定する。"""

    def _data(self, **overrides):
        data = {
            "today": TODAY,
            "themes": [],
            "x_posts": [],
            "data_updates": [],
            "live_cache": {},
        }
        data.update(overrides)
        return data

    def _update(self, **kwargs):
        base = {
            "theme": "takaichi",
            "date": TODAY,
            "raw": 100,
            "duplicates": 0,
            "new": 100,
            "opinions": 80,
            "errors": 0,
            "status": "validated",
            "checks_ok": True,
            "next_collect_at": None,
            "minutes": 20,
        }
        base.update(kwargs)
        return base

    def test_opinions_halving_is_reported(self):
        found = actions.anomalies(
            self._data(
                data_updates=[
                    self._update(opinions=30),
                    self._update(date=TODAY - dt.timedelta(days=7), opinions=100),
                ]
            )
        )
        self.assertTrue(any("半分以下" in item["title"] for item in found))

    def test_small_drop_is_not_reported(self):
        found = actions.anomalies(
            self._data(
                data_updates=[
                    self._update(opinions=80),
                    self._update(date=TODAY - dt.timedelta(days=7), opinions=100),
                ]
            )
        )
        self.assertFalse(any("半分以下" in item["title"] for item in found))

    def test_two_empty_runs_in_a_row_are_reported(self):
        found = actions.anomalies(
            self._data(
                data_updates=[
                    self._update(new=0),
                    self._update(date=TODAY - dt.timedelta(days=7), new=0),
                ]
            )
        )
        self.assertTrue(any("新規0件が2回" in item["title"] for item in found))

    def test_one_empty_run_is_not_reported(self):
        found = actions.anomalies(
            self._data(
                data_updates=[
                    self._update(new=0),
                    self._update(date=TODAY - dt.timedelta(days=7), new=50),
                ]
            )
        )
        self.assertFalse(any("新規0件" in item["title"] for item in found))

    def test_repeated_fetch_failures_are_reported(self):
        found = actions.anomalies(
            self._data(live_cache={"ga4": {"consecutive_failures": 3, "last_error": "認証が失効"}})
        )
        self.assertTrue(any("3 回続けて失敗" in item["title"] for item in found))

    def test_single_fetch_failure_is_not_reported(self):
        found = actions.anomalies(
            self._data(live_cache={"ga4": {"consecutive_failures": 1, "last_error": "一時的な失敗"}})
        )
        self.assertFalse(any("失敗" in item["title"] for item in found))

    def test_page_newer_than_ledger_is_not_an_anomaly(self):
        """共有パーツの変更で全ページが一斉に変わるのは通常の運用。ここで鳴らさない。"""
        theme = next(t for t in collect.collect_themes(TODAY) if t["html"] and t["updated_at"])
        found = actions.anomalies(self._data(themes=[dict(theme, updated_at=dt.date(2026, 1, 1))]))
        self.assertFalse(
            any("ずれています" in item["title"] or "変わっていません" in item["title"] for item in found),
            "ページのほうが新しいだけで警告が出ている",
        )

    def test_ledger_ahead_of_the_page_is_an_anomaly(self):
        """台帳だけ進んでページが変わっていないのは、公開し忘れの疑い。"""
        theme = next(t for t in collect.collect_themes(TODAY) if t["html"] and t["updated_at"])
        # 台帳の日付は「いま」から十分先にする。固定の日付だと、CI（履歴が浅い取り出しでは、ページの最終コミット日＝最新コミットの日）で
        # 日がたつと差が3日以内になって警告が出ず、テストが落ちる（2026-12-29 に発生）
        ahead = max(dt.date.today(), TODAY) + dt.timedelta(days=30)
        found = actions.anomalies(self._data(themes=[dict(theme, updated_at=ahead)]))
        self.assertTrue(any("変わっていません" in item["title"] for item in found))


class AnomalyRenderTests(unittest.TestCase):
    """気になる変化の表示。件数が多いと読まれなくなるので、上位だけ見せて残りは折りたたむ。"""

    @staticmethod
    def _item(i):
        return {"tone": "warn", "title": f"item {i}", "detail": f"detail {i}"}

    def test_empty_list_renders_nothing(self):
        self.assertEqual(render._anomalies([]), "")

    def test_short_list_has_no_collapse(self):
        html = render._anomalies([self._item(i) for i in range(3)])
        self.assertNotIn("<details", html)
        self.assertEqual(html.count("<li"), 3)

    def test_long_list_shows_top_five_and_collapses_rest(self):
        html = render._anomalies([self._item(i) for i in range(8)])
        before_details = html.split("<details", 1)[0]
        self.assertEqual(before_details.count("<li"), render.ANOMALY_HEAD_COUNT)
        self.assertIn("他 3 件を見る", html)


class NextSectionRenderTests(unittest.TestCase):
    """次の一手の表示。生コマンドは折りたたみの中に入れ、オーナー向けの要約と分離する。"""

    def test_commands_are_collapsed_by_default(self):
        # next_action() の選び方（期限順）は日によって変わるため、コマンドを持つ
        # "refresh" 種別を直接組み立てて、折りたたみの中身だけを固定して検査する。
        theme = next(t for t in collect.collect_themes(TODAY) if t["update_mode"] == "adapter")
        action = {
            "kind": "refresh",
            "title": f"{theme['title']} のテスト更新",
            "why": "テスト用の次の一手です",
            "tone": "warn",
            "minutes": 30,
            "last": None,
            "readiness": actions.readiness(theme, sample_files=[]),
            "blocks": [actions.command_block(theme, TODAY, promote=False)],
            "rest": [],
        }
        data = build_data()
        data["next"] = action
        html = render.section_next(data)
        self.assertIn('<details class="rest">', html)
        before_details = html.split('<details class="rest">', 1)[0]
        self.assertNotIn("scripts/refresh_topic.py", before_details)
        self.assertIn("実行手順を見る", html)
        self.assertIn("scripts/refresh_topic.py", html)


class TaskFieldTests(unittest.TestCase):
    """TASK_BOARD.md の任意欄。未記入でも従来どおり動くこと。"""

    @classmethod
    def setUpClass(cls):
        cls.tasks = collect.collect_tasks()

    def test_every_task_has_all_fields_even_when_blank(self):
        for task in self.tasks:
            for field in collect.TASK_FIELDS.values():
                self.assertIn(field, task, f'課題{task["id"]} に {field} が無い')

    def test_status_is_still_read(self):
        self.assertTrue(all(task["status"] for task in self.tasks), "状態欄が読めていない課題がある")

    def test_optional_fields_are_read_when_present(self):
        filled = [task for task in self.tasks if task["next_step"]]
        self.assertTrue(filled, "任意欄を書いた課題が1件も読めていない")
        waiting = [task for task in self.tasks if task["waiting_on"]]
        self.assertTrue(waiting, "判断待ち欄が読めていない")
        deadlines = [task for task in self.tasks if task["deadline"]]
        self.assertTrue(deadlines, "期限欄が読めていない")


class LiveCacheTests(unittest.TestCase):
    """実測値キャッシュ。失敗が前回の正常値を消さないことを固定する。"""

    NOW = dt.datetime(2026, 8, 10, 9, 0)
    LATER = dt.datetime(2026, 8, 12, 9, 0)

    def test_success_records_both_timestamps(self):
        entry = collect.merge_live_result(None, {"activeUsers": 120}, "", self.NOW)
        self.assertEqual(entry["value"], {"activeUsers": 120})
        self.assertEqual(entry["last_success_at"], "2026-08-10T09:00:00")
        self.assertEqual(entry["last_attempt_at"], "2026-08-10T09:00:00")
        self.assertEqual(entry["consecutive_failures"], 0)

    def test_failure_keeps_the_previous_good_value(self):
        good = collect.merge_live_result(None, {"activeUsers": 120}, "", self.NOW)
        failed = collect.merge_live_result(good, None, "認証が失効しています", self.LATER)
        self.assertEqual(failed["value"], {"activeUsers": 120}, "失敗で前回の数字が消えた")
        self.assertEqual(failed["last_success_at"], "2026-08-10T09:00:00", "成功日時が上書きされた")
        self.assertEqual(failed["last_attempt_at"], "2026-08-12T09:00:00")
        self.assertEqual(failed["last_error"], "認証が失効しています")

    def test_consecutive_failures_accumulate_and_reset(self):
        entry = collect.merge_live_result(None, None, "1回目", self.NOW)
        entry = collect.merge_live_result(entry, None, "2回目", self.LATER)
        self.assertEqual(entry["consecutive_failures"], 2)
        entry = collect.merge_live_result(entry, {"ok": 1}, "", self.LATER)
        self.assertEqual(entry["consecutive_failures"], 0)
        self.assertEqual(entry["last_error"], "")

    def test_cache_lives_outside_git(self):
        relative = collect.LIVE_CACHE.relative_to(ROOT)
        result = subprocess.run(
            ["git", "check-ignore", "-q", str(relative)], cwd=ROOT, capture_output=True
        )
        self.assertEqual(result.returncode, 0, f"{relative} が .gitignore に入っていない")

    def test_broken_cache_file_is_treated_as_empty(self):
        original = collect.LIVE_CACHE
        try:
            collect.LIVE_CACHE = ROOT / "tests" / "__nonexistent_cache__.json"
            self.assertEqual(collect.read_live_cache(), {})
        finally:
            collect.LIVE_CACHE = original


class FetchThenHealthOrderTests(unittest.TestCase):
    """--fetch の回に、取得後の状態が画面に出ること。

    取得元の状態はキャッシュの「最後に取れた日」から判定する。判定を取得より先に行うと、
    取得に成功しても --fetch の回だけ「40日前・使えない」と出て、もう一度作り直すまで直らない
    （2026-10-06 に実際に発生）。
    """

    TODAY = dt.date(2026, 10, 6)
    OLD = "2026-08-27T09:00:00"
    FRESH = "2026-10-06T22:00:00"

    def _cache(self, when: str) -> dict:
        return {
            key: {"last_attempt_at": when, "last_success_at": when, "last_error": "", "consecutive_failures": 0, "value": {}}
            for key, _ in collect.LIVE_SOURCES
        }

    def _build_health(self, *, fetch: bool) -> dict:
        """build() を呼び、render に渡る直前の health を {取得元名: ok} で返す。"""
        import json
        import tempfile
        from unittest import mock

        sys.path.insert(0, str(ROOT / "scripts"))
        import build_admin_dashboard

        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "live-metrics.json"
            cache_path.write_text(json.dumps(self._cache(self.OLD)), encoding="utf-8")

            def fake_fetch(*_args, **_kwargs):
                # 本物と同じく、取得に成功したらキャッシュを新しい日付で書き換える
                cache_path.write_text(json.dumps(self._cache(self.FRESH)), encoding="utf-8")
                return {"fetched_at": dt.datetime(2026, 10, 6, 22, 0)}

            with mock.patch.object(collect, "LIVE_CACHE", cache_path), \
                    mock.patch.object(collect, "fetch_live_metrics", fake_fetch), \
                    mock.patch.object(build_admin_dashboard.render, "render", lambda data: data):
                data = build_admin_dashboard.build(fetch=fetch, today=self.TODAY)
        return {c["name"]: c["ok"] for c in data["health"] if c["name"] in {label for _, label in collect.LIVE_SOURCES}}

    def test_fetch_run_shows_the_state_after_fetching(self):
        health = self._build_health(fetch=True)
        self.assertEqual(set(health.values()), {True}, f"取得に成功したのに古い状態が出ている: {health}")

    def test_run_without_fetch_still_reports_the_stale_cache(self):
        # 取得しない回は、キャッシュのとおり「使えない」と出る（取得しないのに良く見せない）
        health = self._build_health(fetch=False)
        self.assertEqual(set(health.values()), {False}, f"取得していないのに状態が変わった: {health}")


class OutputLocationTests(unittest.TestCase):
    def test_output_is_outside_docs(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import build_admin_dashboard

        relative = build_admin_dashboard.DEFAULT_OUTPUT.relative_to(ROOT)
        self.assertNotEqual(relative.parts[0], "docs", "公開ディレクトリに書き出している")

    def test_output_directory_is_git_ignored(self):
        result = subprocess.run(
            ["git", "check-ignore", "-q", "company/dashboard/dashboard.html"],
            cwd=ROOT,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0, "company/dashboard/ が .gitignore に入っていない")


if __name__ == "__main__":
    unittest.main()
