"""消費税減税ページの投票後カード（docs/consumption-tax-minority-card.js）を固定する。

見本と設計：調査/2026-12-23_少数派チェックの見本/説明.md。守ること：
中立な言い回し（多数派・少数派の語を使わない）／カードは読むだけで投票には触れない／
母数300件未満・論点30件未満は出さない／生成器から入る（手書きの差し替えにしない）。
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from scripts import consumption_tax_type_page as type_page

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "docs/consumption-tax-minority-card.js").read_text(encoding="utf-8")
PAGE = (ROOT / "docs/consumption-tax-cut-reaction-map.html").read_text(encoding="utf-8")
CSS = (ROOT / "docs/consumption-tax-type.css").read_text(encoding="utf-8")
DATA = json.loads((ROOT / "docs/data/themes/consumption-tax-cut.json").read_text(encoding="utf-8"))
CHOICES = json.loads((ROOT / "configs/consumption-tax-vote-choices.json").read_text(encoding="utf-8"))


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
        self.assertIn("'data/themes/consumption-tax-cut.json'", JS)

    def test_small_sample_guard(self):
        self.assertIn("MIN_TOTAL = 300, MIN_ISSUE = 30", JS)
        self.assertGreaterEqual(DATA["opinion_count"], 300)

    def test_card_ids_match_published_vote_ids(self):
        """カードは投票の固定IDで論点を引く。公開済みの投票IDと公開JSONの論点IDが同じ集合であること。"""
        self.assertEqual({i["id"] for i in CHOICES["issues"]}, {i["id"] for i in DATA["issues"]})
        self.assertEqual(sum(i["count"] for i in DATA["issues"]), DATA["opinion_count"])

    def test_card_names_match_vote_button_names(self):
        """カードに出す論点名は、投票ボタンの名前と同じ言葉（「その他」だけは投稿の区分名として公開データのまま）。"""
        buttons = dict(re.findall(r"\{id:'([^']+)',slot:\d+,k:'([^']+)'", PAGE))
        labels = dict(re.findall(r"'(consumption-tax-cut-[a-z-]+)': '([^']+)'", JS))
        named = {i["id"] for i in DATA["issues"] if i["kind"] != "other"}
        self.assertEqual(set(labels), named)
        for issue_id, label in labels.items():
            self.assertEqual(label, buttons[issue_id], issue_id)
        self.assertIn("labelOf(me)", JS)
        self.assertNotIn("me.label", JS)

    def test_loaded_by_generator_once_before_vote_script(self):
        tag = f'<script src="consumption-tax-minority-card.js?v={type_page.MINORITY_CARD_VERSION}"></script>'
        self.assertEqual(PAGE.count(tag), 1)
        self.assertLess(PAGE.index(tag), PAGE.index("var TOPIC='consumption-tax-cut-issue-stance-v1'"))
        self.assertIn(f'consumption-tax-type.css?v={type_page.CSS_VERSION}', PAGE)
        self.assertIn(".st .mc .mc-rows", CSS)

    def test_other_pages_do_not_load_card(self):
        for page in (ROOT / "docs").glob("*.html"):
            if page.name != "consumption-tax-cut-reaction-map.html":
                self.assertNotIn("consumption-tax-minority-card", page.read_text(encoding="utf-8"), page.name)


if __name__ == "__main__":
    unittest.main()
