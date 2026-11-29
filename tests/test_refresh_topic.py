import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

from scripts.refresh_topic import (
    ROOT,
    _replace_theme_fields,
    apply_manifest_targets,
    archive_wave,
    classifier_schema,
    identity,
    load_multi_promotion_manifest,
    load_pipeline_config,
    next_collection_date,
    owner_confirmed_sample_period,
    load_promotion_manifest,
    prepare_archived_resume,
    prepare_promotion_manifest,
    preserve_other_theme_pages,
    prepare_public_candidate_bundle_multi,
    prepare_multi_promotion_manifest,
    promote,
    ensure_no_pending_wave,
    publication_schedule_fields,
    publication_new_count,
    record_collection_schedule,
    record_pending_wave,
    validate_sets,
    write_json,
)
from scripts.sync_portal_stats import parse_themes_yaml
from tests.test_refresh_completion import fixture_receipt


def classified(tweet_id: str, issue: str = "中傷動画・説明責任") -> dict:
    return {
        "tweet_id": tweet_id,
        "url": f"https://x.com/example/status/{tweet_id}",
        "text": f"test {tweet_id}",
        "fetched_at": "2026-08-06T00:00:00+09:00",
        "classification": {
            "main_issue": issue,
            "stance": "批判・追及",
            "intensity": "medium",
            "is_relevant": True,
            "is_opinion": True,
            "summary": "説明責任を求める意見",
            "reason": "test",
            "confidence": 0.9,
            "article_usable": True,
            "risk": "low",
        },
    }


class RefreshTopicTests(unittest.TestCase):
    def test_candidate_keeps_unrelated_theme_pages_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'root'
            candidate = Path(directory) / 'candidate'
            page = Path('docs/other-reaction-map.html')
            source = Path('data/page-sources/other.html')
            current = Path('docs/current-reaction-map.html')
            for base in (root, candidate):
                for path in (page, source, current):
                    (base / path).parent.mkdir(parents=True, exist_ok=True)
                    (base / path).write_text('original' if base == root else 'generated')
            targets = {path: candidate / path for path in (page, source, current)}
            themes = {'other': {'html': str(page)}, 'current': {'html': str(current)}}
            preserve_other_theme_pages(root, candidate, themes, 'current', targets)
            self.assertEqual((candidate / page).read_text(), 'original')
            self.assertEqual((candidate / source).read_text(), 'original')
            self.assertEqual((candidate / current).read_text(), 'generated')
            self.assertEqual(set(targets), {current})

    def test_publication_uses_saved_wave_count_when_resuming(self):
        self.assertEqual(publication_new_count({"new": 0, "saved_wave_new": 60}), 60)
        self.assertEqual(publication_new_count({"new": 12}), 12)

    def test_owner_confirmed_bike_period_keeps_start_and_extends_end(self):
        theme = {
            "sample_period": "2026-06-27〜2026-09-12",
            "sample_period_source": "owner_confirmed",
        }

        self.assertEqual(
            owner_confirmed_sample_period(theme, "2026-09-28"),
            "2026-06-27〜2026-09-28",
        )

    def test_owner_confirmed_period_rejects_unknown_or_non_owner_source(self):
        with self.assertRaises(ValueError):
            owner_confirmed_sample_period(
                {"sample_period": "unknown", "sample_period_source": "owner_confirmed"},
                "2026-09-28",
            )
        with self.assertRaises(ValueError):
            owner_confirmed_sample_period(
                {"sample_period": "2026-06-27", "sample_period_source": "generated"},
                "2026-09-28",
            )

    def test_manifest_application_uses_the_fixed_candidate_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage = root / ".staging/refresh/topic/run-1"
            source = stage / "public-candidate/docs/index.html"
            source.parent.mkdir(parents=True)
            source.write_text("approved candidate", encoding="utf-8")
            target = root / "docs/index.html"
            target.parent.mkdir(parents=True)
            target.write_text("old public page", encoding="utf-8")

            with patch("scripts.refresh_topic.run") as mocked_run, patch(
                "scripts.refresh_topic.backup_private"
            ) as mocked_backup:
                apply_manifest_targets(
                    root,
                    stage,
                    {Path("docs/index.html"): source},
                    Path("/outside-backup"),
                )

            self.assertEqual(target.read_text(encoding="utf-8"), "approved candidate")
            # 公開反映のあとに回す検査の本数。2026-09-06 に「収集回ごとの出所」を足して6本。
            # 増減したら、検査を足し忘れ／外し忘れていないかをここで気づける。
            self.assertEqual(mocked_run.call_count, 6)
            mocked_backup.assert_called_once_with(root, Path("/outside-backup"))

    def test_promotion_manifest_binds_candidate_without_touching_target(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage = root / ".staging/refresh/topic/run-1"
            write_json(stage / "cumulative-candidate.json", [classified("1")])
            candidate_page = stage / "page.html"
            candidate_page.write_text("candidate", encoding="utf-8")
            public_page = root / "docs/page.html"
            public_page.parent.mkdir(parents=True)
            public_page.write_text("public", encoding="utf-8")
            (root / "THEMES.yaml").write_text(
                "themes:\n  topic:\n    sample_file: social-samples/topic.json\n",
                encoding="utf-8",
            )

            fixture_receipt(root, "topic", stage)
            manifest = prepare_promotion_manifest(
                root,
                "topic",
                "2026-08-29",
                "run-1",
                stage,
                {"raw": 1, "new": 1, "opinions": 1, "next_collect_at": "2026-09-12"},
                {Path("docs/page.html"): candidate_page},
            )

            self.assertEqual(public_page.read_text(encoding="utf-8"), "public")
            loaded, targets = load_promotion_manifest(root, stage, "topic", "2026-08-29", "run-1")
            self.assertEqual(loaded["manifest_sha256"], manifest["manifest_sha256"])
            self.assertEqual(loaded["report"]["new"], 1)
            self.assertEqual(loaded["report"]["opinions"], 1)
            self.assertEqual(targets[Path("docs/page.html")], candidate_page.resolve())

            candidate_page.write_text("changed after approval", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "承認後に公開候補が変わりました"):
                load_promotion_manifest(root, stage, "topic", "2026-08-29", "run-1")

    def test_promotion_manifest_uses_saved_wave_counts_when_resuming(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage = root / ".staging/refresh/topic/run-1"
            write_json(stage / "cumulative-candidate.json", [classified("1")])
            candidate_page = stage / "page.html"
            candidate_page.write_text("candidate", encoding="utf-8")
            (root / "THEMES.yaml").write_text(
                "themes:\n  topic:\n    sample_file: social-samples/topic.json\n",
                encoding="utf-8",
            )

            fixture_receipt(root, "topic", stage)
            manifest = prepare_promotion_manifest(
                root,
                "topic",
                "2026-08-29",
                "run-1",
                stage,
                {
                    "raw": 666,
                    "new": 0,
                    "opinions": 0,
                    "saved_wave_new": 562,
                    "saved_wave_opinions": 483,
                    "next_collect_at": "2026-09-12",
                },
                {Path("docs/page.html"): candidate_page},
            )

            self.assertEqual(manifest["report"]["new"], 562)
            self.assertEqual(manifest["report"]["opinions"], 483)

            reviewed = prepare_promotion_manifest(
                root, "topic", "2026-08-29", "run-1", stage,
                {"raw": 666, "new": 562, "opinions": 450,
                 "saved_wave_new": 562, "saved_wave_opinions": 483,
                 "body_review": "data/verification/review.json"},
                {Path("docs/page.html"): candidate_page},
            )
            self.assertEqual(reviewed["report"]["opinions"], 450)

    def test_archived_resume_preserves_wave_and_filters_against_current_canonical(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage = root / ".staging/refresh/topic/run"
            archived = root / "social-samples/updates/topic/2026-08-14"
            current = [classified("1"), classified("2")]
            saved_wave = [classified("2"), classified("3")]
            for path, value in (
                (stage / "raw.json", saved_wave),
                (stage / "new-only.json", saved_wave),
                (stage / "classified-wave.json", saved_wave),
                (archived / "raw.json", saved_wave),
                (archived / "classified.json", saved_wave),
                (
                    archived / "report.json",
                    {"new": 2, "opinions": 2, "next_collect_at": "2026-08-21"},
                ),
            ):
                write_json(path, value)

            saved_report = prepare_archived_resume(
                root, "topic", "2026-08-14", stage, current
            )

            self.assertEqual(saved_report["new"], 2)
            self.assertEqual(
                [row["tweet_id"] for row in json.loads((stage / "new-only.json").read_text())],
                ["3"],
            )
            self.assertEqual(
                [row["tweet_id"] for row in json.loads((stage / "classified-wave.json").read_text())],
                ["3"],
            )
            self.assertEqual(
                [row["tweet_id"] for row in json.loads((archived / "classified.json").read_text())],
                ["2", "3"],
            )

    def test_all_themes_have_pipeline_refresh_config_and_classifier_schema(self):
        themes = parse_themes_yaml()
        pipelines = load_pipeline_config()
        self.assertEqual(set(themes), set(pipelines))
        for topic, theme in themes.items():
            self.assertTrue((ROOT / theme["refresh_config"]).is_file(), topic)
            classifier = ROOT / pipelines[topic]["classifier"]
            self.assertTrue(classifier.is_file(), topic)
            issues, stances = classifier_schema(classifier)
            self.assertTrue(issues, topic)
            self.assertTrue(stances, topic)

    def test_identity_uses_status_id_before_canonical_url(self):
        self.assertEqual(
            identity({"url": "https://x.com/example/status/123?ref=test"}),
            "tweet:123",
        )

    def test_common_set_invariants(self):
        current = [classified("1")]
        raw = [classified("1"), classified("2")]
        report = validate_sets(current, raw, [raw[1]], [raw[1]])
        self.assertEqual(report["duplicates"], 1)
        self.assertEqual(report["candidate"], 2)

    def test_cadence_uses_two_low_waves_and_two_zero_waves(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            previous = root / "data/verification/updates/topic/2026-08-01/report.json"
            write_json(previous, {"new": 5, "opinions": 5})
            self.assertEqual(
                next_collection_date(root, "topic", "2026-08-10", {"new": 4, "opinions": 4}),
                "2026-09-07",
            )
            write_json(previous, {"new": 0, "opinions": 0})
            self.assertIsNone(
                next_collection_date(root, "topic", "2026-08-10", {"new": 0, "opinions": 0})
            )

    def test_cadence_pushes_later_to_avoid_another_themes_collect_at(self):
        # 前回報告なし(latest=None)なので、既定の14日サイクル(2026-08-10 + 14日 = 2026-08-24)が基準になる。
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "THEMES.yaml").write_text(
                "themes:\n  other:\n    collect_at: 2026-08-24\n",
                encoding="utf-8",
            )
            self.assertEqual(
                next_collection_date(root, "topic", "2026-08-10", {"new": 4, "opinions": 4}),
                "2026-08-25",
            )

    def test_cadence_collision_avoidance_chains_past_consecutive_days_without_moving_earlier(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "THEMES.yaml").write_text(
                "themes:\n"
                "  a:\n"
                "    collect_at: 2026-08-24\n"
                "  b:\n"
                "    collect_at: 2026-08-25\n",
                encoding="utf-8",
            )
            self.assertEqual(
                next_collection_date(root, "topic", "2026-08-10", {"new": 4, "opinions": 4}),
                "2026-08-26",
            )

    def test_cadence_collision_avoidance_ignores_the_topics_own_existing_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "THEMES.yaml").write_text(
                "themes:\n  topic:\n    collect_at: 2026-08-24\n",
                encoding="utf-8",
            )
            self.assertEqual(
                next_collection_date(root, "topic", "2026-08-10", {"new": 4, "opinions": 4}),
                "2026-08-24",
            )

    def test_cadence_uses_new_count_when_classifier_has_no_opinion_flag(self):
        """憲法改正のように is_opinion を出さないテーマでも件数ルールが効くこと。"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(
                next_collection_date(
                    root,
                    "topic",
                    "2026-08-08",
                    {"new": 220, "opinions": 0, "opinion_flag_available": False},
                ),
                "2026-08-15",
            )

    def test_cadence_keeps_opinion_count_when_classifier_has_flag(self):
        """is_opinion を出すテーマで「意見0件」を新規件数で上書きしないこと。"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(
                next_collection_date(
                    root,
                    "topic",
                    "2026-08-08",
                    {"new": 100, "opinions": 0, "opinion_flag_available": True},
                ),
                "2026-08-22",
            )

    def test_cadence_reads_legacy_report_without_opinion_flag(self):
        """opinion_flag_available を持たない過去回を「意見20件未満」と誤読しないこと。"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            previous = root / "data/verification/updates/topic/2026-08-08/report.json"
            write_json(previous, {"new": 220, "opinions": 0})
            self.assertEqual(
                next_collection_date(
                    root,
                    "topic",
                    "2026-08-15",
                    {"new": 30, "opinions": 0, "opinion_flag_available": False},
                ),
                "2026-08-29",
            )

    def test_collection_registry_update_does_not_advance_updated_at(self):
        text = (
            "themes:\n  topic:\n    collect_at: 2026-08-04\n    refresh_at:\n"
            "    updated_at: 2026-07-26\n    collect_delta: 12\n"
        )
        changed = _replace_theme_fields(
            text,
            "topic",
            {"collect_at": "2026-08-18", "last_refresh_attempt_at": "2026-08-04"},
        )
        self.assertIn("collect_at: 2026-08-18", changed)
        self.assertIn("last_refresh_attempt_at: 2026-08-04", changed)
        self.assertIn("updated_at: 2026-07-26", changed)
        self.assertIn("collect_delta: 12", changed)

    def test_blank_registry_field_keeps_yaml_space_when_filled(self):
        text = "themes:\n  topic:\n    refresh_at:\n    collect_at: 2026-08-21\n"
        changed = _replace_theme_fields(
            text, "topic", {"refresh_at": "2026-08-21"}
        )
        self.assertIn("refresh_at: 2026-08-21", changed)

    def test_two_zero_waves_set_explicit_event_driven_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "THEMES.yaml").write_text(
                "themes:\n  topic:\n    collect_at: 2026-08-04\n    refresh_at:\n",
                encoding="utf-8",
            )
            record_collection_schedule(root, "topic", "2026-08-04", None)
            text = (root / "THEMES.yaml").read_text(encoding="utf-8")
            self.assertIn("collect_at: \n", text)
            self.assertIn("collect_mode: event-driven", text)

    def test_collection_with_new_rows_keeps_collect_at_and_marks_pending_wave(self):
        # 収集と公開は同じセッションで行う。集めただけでは予定日を進めない（2026-09-25〜）
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "THEMES.yaml").write_text(
                "themes:\n  topic:\n    collect_at: 2026-09-26\n    refresh_at: 2026-09-26\n"
                "    last_refresh_attempt_at: 2026-09-18\n",
                encoding="utf-8",
            )
            record_pending_wave(root, "topic", "2026-09-26")
            themes = parse_themes_yaml(root / "THEMES.yaml")
            self.assertEqual(themes["topic"]["collect_at"], "2026-09-26")
            self.assertEqual(themes["topic"]["pending_wave"], "2026-09-26")
            with self.assertRaisesRegex(ValueError, "未公開の更新回 2026-09-26"):
                ensure_no_pending_wave(themes["topic"], "topic", resume=False)
            ensure_no_pending_wave(themes["topic"], "topic", resume=True)

    def test_publication_sets_one_schedule_date_and_clears_pending_wave(self):
        text = (
            "themes:\n  topic:\n    collect_at: 2026-09-26\n    refresh_at: 2026-09-25\n"
            "    pending_wave: 2026-09-26\n    collect_mode: scheduled\n"
        )
        changed = _replace_theme_fields(text, "topic", publication_schedule_fields("2026-10-03"))
        self.assertIn("collect_at: 2026-10-03", changed)
        self.assertIn("refresh_at: 2026-10-03", changed)
        self.assertNotIn("pending_wave", changed)
        again = _replace_theme_fields(changed, "topic", publication_schedule_fields("2026-10-10"))
        self.assertNotIn("pending_wave", again)

    def test_publication_to_event_driven_blanks_both_dates(self):
        text = "themes:\n  topic:\n    collect_at: 2026-09-26\n    refresh_at: 2026-09-26\n    collect_mode: scheduled\n"
        changed = _replace_theme_fields(text, "topic", publication_schedule_fields(None))
        self.assertIn("collect_at: \n", changed)
        self.assertIn("refresh_at: \n", changed)
        self.assertIn("collect_mode: event-driven", changed)

    def test_registry_keeps_collect_and_refresh_on_the_same_date(self):
        # 公開更新の予定日が収集より先に来ると、公開するものが無い空振りの更新作業が生まれる
        themes = parse_themes_yaml(ROOT / "THEMES.yaml")
        mismatched = {
            name: (theme["collect_at"], theme["refresh_at"])
            for name, theme in themes.items()
            if theme["collect_mode"] == "scheduled"
            and not theme.get("pending_wave")
            and (theme["collect_at"] or None) != (theme["refresh_at"] or None)
        }
        self.assertEqual(mismatched, {}, "collect_at と refresh_at は同じ日にそろえる（DATA_REFRESH.md 基本方針）")

    def test_promotion_backup_failure_restores_public_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "configs").mkdir()
            (root / "docs").mkdir()
            (root / "social-samples").mkdir()
            (root / "THEMES.yaml").write_text(
                "themes:\n  topic:\n    title: Topic\n    html: docs/topic.html\n"
                "    sample_file: social-samples/topic.json\n    sample_period: unknown\n"
                "    sample_source: test\n    published: done\n    page_v3: done\n"
                "    collect_at: 2026-08-18\n    refresh_at: 2026-08-18\n"
                "    updated_at: 2026-07-26\n    collect_delta: 1\n",
                encoding="utf-8",
            )
            write_json(root / "configs/theme-seo.json", {"themes": [{"id": "topic", "dateModified": "2026-07-26"}]})
            original = [classified("1")]
            candidate = original + [classified("2")]
            write_json(root / "social-samples/topic.json", original)
            (root / "docs/topic.html").write_text("old page", encoding="utf-8")
            stage = root / "stage"
            write_json(stage / "cumulative-candidate.json", candidate)
            (stage / "page.html").write_text("new page", encoding="utf-8")
            original_registry = (root / "THEMES.yaml").read_text(encoding="utf-8")
            fixture_receipt(root, "topic", stage)

            with patch("scripts.refresh_topic.run"), patch(
                "scripts.refresh_topic.backup_private", side_effect=RuntimeError("backup failed")
            ):
                with self.assertRaisesRegex(RuntimeError, "backup failed"):
                    promote(
                        root,
                        "topic",
                        "2026-08-06",
                        stage,
                        {"new": 1, "opinions": 1},
                        {Path("docs/topic.html"): stage / "page.html"},
                        root.parent / "backup",
                    )

            self.assertEqual(json.loads((root / "social-samples/topic.json").read_text()), original)
            self.assertEqual((root / "docs/topic.html").read_text(encoding="utf-8"), "old page")
            self.assertEqual((root / "THEMES.yaml").read_text(encoding="utf-8"), original_registry)

    def test_failed_backup_does_not_commit_private_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage = root / "stage"
            write_json(stage / "raw.json", [classified("1")])
            write_json(stage / "classified-wave.json", [classified("1")])
            report = {"new": 1, "opinions": 1}

            def fail_backup(_root, _destination):
                raise RuntimeError("backup failed")

            with self.assertRaisesRegex(RuntimeError, "backup failed"):
                archive_wave(
                    root,
                    "topic",
                    "2026-08-04",
                    stage,
                    report,
                    root.parent / "backup",
                    backup_func=fail_backup,
                )
            history = root / "social-samples/updates/topic/2026-08-04"
            self.assertFalse(history.exists())

class MultiTopicPromotionTests(unittest.TestCase):
    """課題59: 複数テーマの公開候補を1つへ束ねる仕組み。"""

    def _write_root(self, root: Path) -> None:
        (root / "THEMES.yaml").write_text(
            "themes:\n"
            "  topic-a:\n"
            "    sample_file: social-samples/topic-a.json\n"
            "    sample_period_source: test\n"
            "    page_update_mode: adapter\n"
            "    updated_at: 2026-09-01\n"
            "    collect_delta: 0\n"
            "    refresh_at: 2026-09-01\n"
            "  topic-b:\n"
            "    sample_file: social-samples/topic-b.json\n"
            "    sample_period_source: test\n"
            "    page_update_mode: adapter\n"
            "    updated_at: 2026-09-01\n"
            "    collect_delta: 0\n"
            "    refresh_at: 2026-09-01\n",
            encoding="utf-8",
        )
        (root / "configs").mkdir()
        write_json(
            root / "configs/theme-seo.json",
            {"themes": [
                {"id": "topic-a", "dateModified": "2026-09-01"},
                {"id": "topic-b", "dateModified": "2026-09-01"},
            ]},
        )
        (root / "social-samples").mkdir()
        write_json(root / "social-samples/topic-a.json", [classified("a-old")])
        write_json(root / "social-samples/topic-b.json", [classified("b-old")])

    def _stage_for(self, root: Path, topic: str, new_id: str) -> Path:
        stage = root / ".staging" / "refresh" / topic / "run-1"
        write_json(stage / "cumulative-candidate.json", json.loads((root / f"social-samples/{topic}.json").read_text()) + [classified(new_id)])
        fixture_receipt(root, topic, stage)
        (stage / "page.html").write_text(f"<html>{topic}</html>", encoding="utf-8")
        return stage

    def _entries(self, root: Path) -> list[dict]:
        stage_a = self._stage_for(root, "topic-a", "a-new")
        stage_b = self._stage_for(root, "topic-b", "b-new")
        return [
            {
                "topic": "topic-a", "run_id": "run-1", "stage": stage_a,
                "report": {"date": "2026-09-20", "raw": 2, "new": 1, "opinions": 1, "next_collect_at": "2026-10-01"},
                "adapter_targets": {Path("docs/topic-a.html"): stage_a / "page.html"}, "adapter": None,
            },
            {
                "topic": "topic-b", "run_id": "run-1", "stage": stage_b,
                "report": {"raw": 2, "new": 1, "opinions": 1, "next_collect_at": "2026-10-01"},
                "adapter_targets": {Path("docs/topic-b.html"): stage_b / "page.html"}, "adapter": None,
            },
        ]

    def test_multi_prepare_merges_topics_and_runs_shared_regeneration_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_root(root)
            entries = self._entries(root)
            combined_stage = root / ".staging" / "refresh" / "multi" / "run-multi-1"

            with patch("scripts.refresh_topic.run") as mocked_run:
                targets = prepare_public_candidate_bundle_multi(root, entries, "2026-09-21", combined_stage)

            # 共有ファイルの再生成コマンドは、テーマ数(2件)に関わらず1セットだけ呼ばれる。
            # 増減したら「まとめてから1回」の前提が崩れていないか、ここで気づける。
            self.assertEqual(mocked_run.call_count, 11)

            # 2テーマぶんのTHEMES.yamlの更新が、同じ1つの候補コピーへ両方とも反映されている。
            registry = parse_themes_yaml(combined_stage / "public-candidate" / "THEMES.yaml")
            self.assertEqual(registry["topic-a"]["updated_at"], "2026-09-20")
            self.assertEqual(registry["topic-b"]["updated_at"], "2026-09-21")

            # テーマ固有ファイル(正典・ページ)もそれぞれ束ねられている。
            self.assertEqual(
                json.loads(targets[Path("social-samples/topic-a.json")].read_text(encoding="utf-8")),
                [classified("a-old"), classified("a-new")],
            )
            self.assertEqual(
                json.loads(targets[Path("social-samples/topic-b.json")].read_text(encoding="utf-8")),
                [classified("b-old"), classified("b-new")],
            )
            self.assertEqual(targets[Path("docs/topic-a.html")].read_text(encoding="utf-8"), "<html>topic-a</html>")
            self.assertEqual(targets[Path("docs/topic-b.html")].read_text(encoding="utf-8"), "<html>topic-b</html>")

    def test_other_topic_refresh_keeps_redesign_artifacts_in_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_root(root)
            entries = self._entries(root)
            stage = root / ".staging/refresh/multi/layout-check"
            events = []

            def finish_layout(candidate):
                events.append("layout")
                result = {}
                for relative in ("data/page-sources/bukatsu-chiiki.html",
                                 "docs/bukatsu-chiiki-reaction-map.html",
                                 "docs/bukatsu-chiiki-classroom.html"):
                    path = candidate / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("rendered", encoding="utf-8")
                    result[Path(relative)] = path
                return result

            with patch("scripts.refresh_topic.run", side_effect=lambda *a, **k: events.append("shared")), \
                 patch("scripts.bukatsu_layout.finish", side_effect=finish_layout):
                targets = prepare_public_candidate_bundle_multi(root, entries, "2026-09-21", stage)
                manifest = prepare_multi_promotion_manifest(root, entries, "2026-09-21", stage, targets)

            self.assertEqual(events, ["shared"] * 8 + ["layout"] + ["shared"] * 3)
            for relative in ("data/page-sources/bukatsu-chiiki.html",
                             "docs/bukatsu-chiiki-reaction-map.html",
                             "docs/bukatsu-chiiki-classroom.html"):
                self.assertEqual(targets[Path(relative)].read_text(), "rendered")
                self.assertIn(relative, json.dumps(manifest))
                self.assertFalse((root / relative).exists())

    def test_multi_prepare_and_apply_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_root(root)
            entries = self._entries(root)
            combined_stage = root / ".staging" / "refresh" / "multi" / "run-multi-1"

            with patch("scripts.refresh_topic.run"):
                targets = prepare_public_candidate_bundle_multi(root, entries, "2026-09-21", combined_stage)
                manifest = prepare_multi_promotion_manifest(root, entries, "2026-09-21", combined_stage, targets)

            self.assertEqual(
                {(item["topic"], item["run_id"]) for item in manifest["topics"]},
                {("topic-a", "run-1"), ("topic-b", "run-1")},
            )

            loaded, loaded_targets = load_multi_promotion_manifest(
                root, combined_stage, [("topic-a", "run-1"), ("topic-b", "run-1")], "2026-09-21"
            )
            self.assertEqual(loaded["manifest_sha256"], manifest["manifest_sha256"])

            with patch("scripts.refresh_topic.run") as mocked_apply_run, patch(
                "scripts.refresh_topic.backup_private"
            ) as mocked_backup:
                apply_manifest_targets(root, combined_stage, loaded_targets, Path("/outside-backup"))

            self.assertEqual(
                json.loads((root / "social-samples/topic-a.json").read_text(encoding="utf-8")),
                [classified("a-old"), classified("a-new")],
            )
            self.assertEqual(
                json.loads((root / "social-samples/topic-b.json").read_text(encoding="utf-8")),
                [classified("b-old"), classified("b-new")],
            )
            self.assertEqual((root / "docs/topic-a.html").read_text(encoding="utf-8"), "<html>topic-a</html>")
            # 適用後の検査6本は単独テーマ版と共通（apply_manifest_targets自体は変更していない）。
            self.assertEqual(mocked_apply_run.call_count, 6)
            mocked_backup.assert_called_once_with(root, Path("/outside-backup"))

    def test_multi_apply_rejects_partial_topic_set(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_root(root)
            entries = self._entries(root)
            combined_stage = root / ".staging" / "refresh" / "multi" / "run-multi-1"

            with patch("scripts.refresh_topic.run"):
                targets = prepare_public_candidate_bundle_multi(root, entries, "2026-09-21", combined_stage)
                prepare_multi_promotion_manifest(root, entries, "2026-09-21", combined_stage, targets)

            # 3テーマぶん承認したのに1テーマだけ適用しようとする、という混在適用を想定。
            with self.assertRaisesRegex(ValueError, "混在適用"):
                load_multi_promotion_manifest(root, combined_stage, [("topic-a", "run-1")], "2026-09-21")

            # 存在しないテーマ・run-idを混ぜて要求しても同様に拒否する。
            with self.assertRaisesRegex(ValueError, "混在適用"):
                load_multi_promotion_manifest(
                    root, combined_stage, [("topic-a", "run-1"), ("topic-c", "run-9")], "2026-09-21"
                )

    def test_multi_apply_rejects_when_file_changed_after_prepare(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_root(root)
            entries = self._entries(root)
            combined_stage = root / ".staging" / "refresh" / "multi" / "run-multi-1"

            with patch("scripts.refresh_topic.run"):
                targets = prepare_public_candidate_bundle_multi(root, entries, "2026-09-21", combined_stage)
                prepare_multi_promotion_manifest(root, entries, "2026-09-21", combined_stage, targets)

            targets[Path("docs/topic-a.html")].write_text("changed after approval", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "承認後に公開候補が変わりました"):
                load_multi_promotion_manifest(
                    root, combined_stage, [("topic-a", "run-1"), ("topic-b", "run-1")], "2026-09-21"
                )

    def test_multi_prepare_result_is_order_independent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_root(root)
            entries = self._entries(root)
            reversed_entries = list(reversed(entries))

            with patch("scripts.refresh_topic.run"):
                targets_forward = prepare_public_candidate_bundle_multi(
                    root, entries, "2026-09-21", root / ".staging" / "forward"
                )
                manifest_forward = prepare_multi_promotion_manifest(
                    root, entries, "2026-09-21", root / ".staging" / "forward", targets_forward
                )
                targets_backward = prepare_public_candidate_bundle_multi(
                    root, reversed_entries, "2026-09-21", root / ".staging" / "backward"
                )
                manifest_backward = prepare_multi_promotion_manifest(
                    root, reversed_entries, "2026-09-21", root / ".staging" / "backward", targets_backward
                )

            def normalized(manifest: dict) -> list[tuple[str, str]]:
                return sorted((item["target"], item["sha256"]) for item in manifest["files"])

            self.assertEqual(normalized(manifest_forward), normalized(manifest_backward))
            self.assertEqual(
                {(item["topic"], item["run_id"]) for item in manifest_forward["topics"]},
                {(item["topic"], item["run_id"]) for item in manifest_backward["topics"]},
            )


if __name__ == "__main__":
    unittest.main()


class AdapterImportTest(unittest.TestCase):
    """`python3 scripts/refresh_topic.py` の起動形（sys.path[0] が scripts/）でも
    テーマ別adapterを読み込めること。2026-08-07 の takaichi 公開はここで落ちた。"""

    def test_adapter_loads_when_only_scripts_dir_is_on_path(self):
        for name in ("bukatsu", "koshitsu"):
            with self.subTest(adapter=name):
                result = subprocess.run(
                    [
                        sys.executable, "-c",
                        "import sys; sys.path.insert(0, 'scripts');"
                        f" from refresh_topic import load_adapter; load_adapter({name!r})",
                    ],
                    cwd=ROOT, capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
