"""再読の過大計上と、取得日不明を後日増分へ流す誤りを防ぐ。"""
import copy
import hashlib
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import build_planet_data as bpd


class RereadEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.posts = [
            {'tweet_id': 'a', 'classification': {'main_issue': '論点', 'is_opinion': True,
                                              'is_relevant': True}, 'fetched_at': '2026-08-01'},
            {'tweet_id': 'b', 'classification': {'main_issue': '論点'},
             'is_opinion': True, 'fetched_at': '2026-09-02'},
            {'tweet_id': 'c', 'classification': {'main_issue': '論点'}, 'is_opinion': True},
            {'tweet_id': 'd', 'classification': {'main_issue': '論点', 'is_opinion': False}},
        ]
        self.records = [{'tweet_id': 'a', 'bucket': 'A'}]
        self.buckets = {'A': {'label': '理由', 'count': 1}}

    def test_legacy_and_nested_flags_use_the_public_contract(self):
        self.assertEqual(bpd.unread_breakdown(self.posts, '論点', set(), date(2026, 9, 1)),
                         (1, 1, 1))

    def test_invalid_date_is_unknown_and_never_growth(self):
        self.posts[0]['fetched_at'] = '不明'
        self.assertEqual(bpd.unread_breakdown(self.posts, '論点', set(), date(2026, 9, 1)),
                         (0, 1, 2))

    def test_uncertain_read_date_never_certifies_growth(self):
        self.assertEqual(bpd.unread_breakdown(self.posts, '論点', {'a'}, date(2026, 9, 1),
                                             review_date_uncertain=True), (0, 0, 2))

    def test_legacy_two_way_call_stops_on_unknown(self):
        with self.assertRaises(SystemExit):
            bpd.split_unread(self.posts, '論点', set(), date(2026, 9, 1))

    def test_current_opinion_membership_and_counts(self):
        self.assertEqual(bpd.validate_reread_records(self.records, self.buckets,
                                                    self.posts, '論点', 3), {'a'})

    def test_duplicate_missing_wrong_issue_and_nonopinion_ids_stop(self):
        variants = [self.records * 2, [{'bucket': 'A'}],
                    [{'tweet_id': 'outside', 'bucket': 'A'}],
                    [{'tweet_id': 'd', 'bucket': 'A'}]]
        for records in variants:
            with self.subTest(records=records), self.assertRaises(SystemExit):
                bpd.validate_reread_records(records, self.buckets, self.posts, '論点', 3)

    def test_aggregate_count_cannot_mask_wrong_bucket(self):
        records = [{'tweet_id': 'a', 'bucket': 'B'}]
        with self.assertRaises(SystemExit):
            bpd.validate_reread_records(records, self.buckets, self.posts, '論点', 3)

    def test_automated_classification_cannot_count_as_body_review(self):
        for flag in [{'body_reviewed': False}, {'review_kind': 'automated_classification'}]:
            records = [dict(self.records[0], **flag)]
            with self.subTest(flag=flag), self.assertRaises(SystemExit):
                bpd.validate_reread_records(records, self.buckets, self.posts, '論点', 3)

    def test_public_count_drift_and_duplicate_canonical_stop(self):
        for posts, expected in [(self.posts, 4), (self.posts + [self.posts[0]], 4)]:
            with self.subTest(expected=expected), self.assertRaises(SystemExit):
                bpd.validate_reread_records(self.records, self.buckets, posts, '論点', expected)

    def test_body_change_is_detected_when_review_has_fingerprint(self):
        self.posts[0]["text"] = "before"
        self.records[0]["text_sha256"] = hashlib.sha256(b"before").hexdigest()
        bpd.validate_reread_records(self.records, self.buckets, self.posts, '論点', 3)
        self.posts[0]["text"] = "after"
        with self.assertRaises(SystemExit):
            bpd.validate_reread_records(self.records, self.buckets, self.posts, '論点', 3)

    def test_unknown_timing_blocks_gate(self):
        data = {'theme_id': 'bukatsu-chiiki', 'totals': {'opinions': 3},
                'issues': [{'count': 3, 'label': '論点', 'sub': {'status': 'reread',
                            'reread_count': 1, 'skipped_count': 0, 'grown_count': 0,
                            'unknown_timing_count': 2}}], 'ocean': {'sunk_continents': []}}
        failures = bpd.independence_gate(data, {'question': '問い'})
        self.assertTrue(any('時' in f and '不明' in f for f in failures))


class ConnectedThemeRegressionTest(unittest.TestCase):
    def test_unresolved_classification_still_blocks(self):
        """分類の確認候補が残っていれば止まる（仕組みそのものの歯止め）。"""
        data = {"theme_id": "t", "totals": {"opinions": 10},
                "issues": [{"count": 10, "label": "論点", "sub": {
                    "status": "reread", "reread_count": 10, "skipped_count": 0,
                    "grown_count": 0, "unknown_timing_count": 0,
                    "classification_review_pending": 1}}],
                "ocean": {"sunk_continents": []}}
        failures = bpd.independence_gate(data, {"question": "問い"})
        self.assertTrue(any("分類" in f for f in failures))

    def test_bike_completed_reading_is_connected_and_decided(self):
        """2026-09-06、97件を意見から外す判断を記録して確認候補が0になった。"""
        data = bpd.build("bike-blue-ticket")
        self.assertEqual(data["reread_summary"]["connected_editorial_count"], data["totals"]["opinions"])
        self.assertGreaterEqual(data["reread_summary"]["connected_editorial_count"], 371)
        self.assertEqual(data["reread_summary"]["not_connected_opinion_count"], 0)
        self.assertEqual(sum(i["sub"]["unknown_timing_count"] for i in data["issues"]), 0)
        cfg = bpd.yaml.safe_load((bpd.ROOT / "configs/planet/bike-blue-ticket.yaml").read_text())
        self.assertEqual(sum(i["sub"].get("classification_review_pending", 0) for i in data["issues"]), 0)
        self.assertEqual(bpd.independence_gate(data, cfg), [])
        rendered = bpd.static_fallback(data)
        self.assertNotIn("enforcement_support", rendered)
        self.assertIn("賛成（取締り強化支持）", rendered)
        self.assertEqual(data["modes"][1]["label"], cfg["stances"][0]["label"])
        self.assertEqual(data["modes"][1]["id"], cfg["stances"][0]["key"])

    def test_elderly_flat_items_filter_each_issue_without_duplication(self):
        """2026-09-30の定期収集後も、両論点の既読数と未読数を分けて数える。

        reread_count（既存の編集再読件数）は据え置きで、unread_count（今回の収集で
        増えた「まだ読み直していない分」）だけが増える。独自性検査の上限は4割で、
        義務化・事故防止は62/283=21.9%、地方の足・移動権は10/39=25.6%と余裕がある。

        2026-10-10、過去の未読72件を追い読みし両論点とも未読0件になった
        （quality/reviews/2026-10-10-elderly-license-revocation-catchup.json）。
        2026-10-13の定期収集（新ルール: 今回分は同じ回で全件本文確認）で、義務化・事故防止13件、
        地方の足・移動権4件を理由区分へ接続し、既読339件・未読0件のまま。
        2026-10-24の定期収集で、義務化・事故防止22件、地方の足・移動権7件を接続し、既読368件・未読0件のまま。
        2026-10-31の定期収集で、義務化・事故防止10件、地方の足・移動権11件を接続し、既読389件・未読0件のまま。
        2026-11-18の定期収集で、義務化・事故防止29件、地方の足・移動権3件を接続し、既読421件・未読0件のまま。
        2026-11-28の定期収集で、義務化・事故防止20件、地方の足・移動権3件を接続した。
        2026-12-06の定期収集で、義務化・事故防止10件、地方の足・移動権3件を理由区分へ接続し、既読457件・未読0件。
        """
        data = bpd.build("elderly-license-revocation")
        self.assertEqual(data["reread_summary"]["connected_editorial_count"], 457)
        reviewed = [i for i in data["issues"] if i["sub"]["status"] == "reread"]
        self.assertEqual(sorted(i["sub"]["reread_count"] for i in reviewed), [70, 387])
        unread_by_count = {i["count"]: i["sub"]["unread_count"] for i in reviewed}
        self.assertEqual(unread_by_count, {387: 0, 70: 0})
        self.assertTrue(all(i["sub"]["skipped_count"] == 0 for i in reviewed))


if __name__ == '__main__':
    unittest.main()


class AnonymousRereadKeyTest(unittest.TestCase):
    def test_resolves_current_key_without_mutating_stored_evidence(self):
        key = hashlib.sha256(b'a').hexdigest()
        records = [{'post_key': key, 'bucket': 'A'}]
        resolved = bpd.resolve_reread_keys(records, [{'tweet_id': 'a'}], '論点')
        self.assertEqual(resolved[0]['tweet_id'], 'a')
        self.assertNotIn('tweet_id', records[0])

    def test_unknown_mixed_or_conflicting_identifiers_fail_closed(self):
        key = hashlib.sha256(b'a').hexdigest()
        for records in ([{'post_key': 'unknown'}],
                        [{'post_key': key}, {'tweet_id': 'a'}],
                        [{'post_key': key, 'tweet_id': 'b'}]):
            with self.subTest(records=records), self.assertRaises(SystemExit):
                bpd.resolve_reread_keys(records, [{'tweet_id': 'a'}], '論点')

    def test_existing_id_records_keep_their_format(self):
        records = [{'tweet_id': 'a'}]
        self.assertEqual(bpd.resolve_reread_keys(records, [{'tweet_id': 'a'}], '論点'), records)
