"""副首都ページの投票後カード（docs/fukushuto-minority-card.js）を固定する。

仕様は消費税と同じ（調査/2026-12-23_少数派チェックの反映記録.md）。守ること：
中立な言い回し（多数派・少数派の語を使わない）／カードは読むだけで投票には触れない／
母数300件未満・論点30件未満は出さない／生成器から入る（手書きの差し替えにしない）／
論点の区分は副首都ページ自身のもの（消費税の区分を流用しない）／副首都以外のページには広げない。
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from scripts import fukushuto_type_page as type_page

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "docs/fukushuto-minority-card.js").read_text(encoding="utf-8")
PAGE = (ROOT / "docs/fukushuto-reaction-map.html").read_text(encoding="utf-8")
CSS = (ROOT / "docs/fukushuto-type.css").read_text(encoding="utf-8")
DATA = json.loads((ROOT / "docs/data/themes/fukushuto.json").read_text(encoding="utf-8"))


def vote_issue_labels() -> list[str]:
    block = re.search(r"var VOTE_ISSUES=\[(.*?)\];", PAGE, re.S).group(1)
    return re.findall(r"\{k:'([^']+)'", block)


class MinorityCardTest(unittest.TestCase):
    def test_neutral_wording(self):
        for word in ("多数派", "少数派", "珍しい", "仲間", "正しい側", "主流"):
            self.assertNotIn(word, JS)
        self.assertIn("意見の正しさや重みを表しません", JS)
        self.assertIn("世論調査ではありません", JS)

    def test_card_only_reads(self):
        for banned in ("VoteStore", "localStorage", "sendBeacon", "XMLHttpRequest", "method:", "POST", "cast-vote"):
            self.assertNotIn(banned, JS)
        self.assertEqual([a.split(",")[0] for a in re.findall(r"fetch\(([^)]*)\)", JS)], ["DATA_URL"])
        self.assertIn("'data/themes/fukushuto.json'", JS)
        self.assertNotIn("consumption", JS)  # 消費税の区分・データを流用しない

    def test_small_sample_guard(self):
        self.assertIn("MIN_TOTAL = 300, MIN_ISSUE = 30", JS)
        self.assertGreaterEqual(DATA["opinion_count"], 300)

    def test_ids_are_the_pages_own_public_issue_ids(self):
        """投票の論点の並び（VOTE_ISSUES）と、カードが引く公開JSONの論点IDが、1対1で対応すること。"""
        ids = re.search(r"VOTE_TO_ID = \[(.*?)\];", JS, re.S).group(1)
        ids = re.findall(r"'([^']+)'", ids)
        public = {i["id"]: i for i in DATA["issues"]}
        self.assertEqual(set(ids), set(public))
        self.assertEqual(sum(i["count"] for i in DATA["issues"]), DATA["opinion_count"])
        labels = vote_issue_labels()
        self.assertEqual(len(labels), len(ids))
        for label, issue_id in zip(labels, ids):
            if public[issue_id]["kind"] == "other":
                self.assertTrue(label.startswith("その他"), label)
            else:
                self.assertEqual(label, public[issue_id]["label"], issue_id)

    def test_loaded_by_generator_once_before_vote_script(self):
        tag = f'<script src="fukushuto-minority-card.js?v={type_page.MINORITY_CARD_VERSION}"></script>'
        self.assertEqual(PAGE.count(tag), 1)
        self.assertLess(PAGE.index(tag), PAGE.index("var TOPIC='fukushuto-issue-stance-v1'"))
        self.assertIn(f"fukushuto-type.css?v={type_page.CSS_VERSION}", PAGE)
        self.assertIn(".st .mc .mc-rows", CSS)

    def test_vote_script_only_gains_one_signal_line(self):
        self.assertEqual(PAGE.count("fukushuto-vote:result"), 1)
        self.assertEqual(JS.count("fukushuto-vote:result"), 2)  # 説明の1回＋聞く1回
        # 送られる中身（論点×立場の番号）は変えていない
        self.assertIn("choiceIdx:issueIdx*STANCES.length+stanceIdx", PAGE)
        self.assertIn("VoteStore.cast({topicId:TOPIC,", PAGE)

    def test_other_pages_do_not_load_card(self):
        for page in (ROOT / "docs").glob("*.html"):
            if page.name != "fukushuto-reaction-map.html":
                self.assertNotIn("fukushuto-minority-card", page.read_text(encoding="utf-8"), page.name)


if __name__ == "__main__":
    unittest.main()
