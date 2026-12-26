"""賃貸の退去費用ページを型（docs/site-type.css）の並びに組み直した結果（scripts/rental_type_page.py）を固定する。

見本と反映の記録は 調査/2026-12-26_賃貸の原状回復の見本/説明.md と 調査/2026-12-26_賃貸の原状回復の反映記録.md。守ることは3つ。
1. 並び：問い→分かれ方→投票→両側の一番多い理由→6つの疑問への答え→調査方法→次の疑問。同じ内容は1回だけ
2. 壊さないもの：題名・説明・canonical・構造化データ（FAQ）・投票のID・出典・件数・割合を出さない疑問（15件未満）の扱い・授業の節・調査条件
3. 型のCSSはこのページだけが読む（他のテーマ・トップ・記事には広げない）
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

from scripts import build_rental_restoration_page as build
from scripts import rental_type_page as type_page

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "rental-restoration-reaction-map.html"
TOPIC = "rental-restoration"
PUBLIC = json.loads((ROOT / "docs/data/themes/rental-restoration.json").read_text(encoding="utf-8"))
SECTIONS = ["first-view", "split", "vote", "top-reasons", "system", "method", "next"]
PRIVATE = [ROOT / "social-samples/rental-restoration_hermes_arena_classified.json", ROOT / "social-samples/rental-restoration_reasons.json"]


class TypePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = PAGE.read_text(encoding="utf-8")
        cls.s = BeautifulSoup(cls.html, "html.parser")

    def test_head_tags_are_closed_so_every_bs4_reads_the_same(self):
        # <link> を閉じないまま bs4 に通すと、版（4.14 と 4.15）で出力が変わり、公開ページと生成結果が食い違う（免許返納で2026-12-19に発生）
        head = self.html[: self.html.index("</head>")]
        outside = re.sub(r"<(script|style)\b.*?</\1>", "", head, flags=re.S)
        self.assertEqual(re.findall(r"<(?:link|meta)\b[^>]*?(?<!/)>", outside), [])

    def test_type_marker_and_css(self):
        self.assertEqual(len(self.s.select('meta[name="rental-type"][content="type-v1"]')), 1)
        hrefs = [x["href"] for x in self.s.select('link[rel="stylesheet"]')]
        self.assertIn("site-type.css?v=1", hrefs)
        self.assertIn("rental-type.css?v=1", hrefs)
        for gone in ("topic-modern.css", "first-view.css", "rental-restoration.css"):
            self.assertFalse([h for h in hrefs if h.startswith(gone)], gone)  # 旧CSSを読まない
        self.assertEqual(self.s.body["class"], ["rental-type"])
        self.assertTrue((ROOT / "docs/rental-type.css").is_file())

    def test_type_css_is_read_only_by_this_page(self):
        for path in (ROOT / "docs").glob("*.html"):
            if path.name == PAGE.name:
                continue
            self.assertNotIn("rental-type.css", path.read_text(encoding="utf-8"), path.name)

    def test_section_order(self):
        main = self.s.select_one("main")
        ids = [e["id"] for e in main.select("#first-view, #split, #vote, #top-reasons, #system, #method, #next")]
        self.assertEqual(ids, SECTIONS)
        self.assertEqual([e["id"] for e in main.select("main > .col > section, main > section, main > div.fold1 > section")], ["first-view", "split", "vote", "top-reasons", "system", "method", "next"])

    def test_seo_and_structured_data_unchanged(self):
        seo = json.loads((ROOT / "configs/theme-seo.json").read_text(encoding="utf-8"))
        theme = next(t for t in seo["themes"] if t["id"] == TOPIC)
        self.assertEqual(self.s.title.text, theme["display_headline"] + "｜SNS反応まっぷ")
        self.assertEqual(self.s.select_one('meta[name="description"]')["content"], theme["description"])
        self.assertEqual(self.s.select_one('link[rel="canonical"]')["href"], "https://sns-reaction-map.jp/rental-restoration-reaction-map.html")
        self.assertFalse(self.s.select('meta[name="robots"]'))  # 見本だけに付けた noindex が本番に混ざらない
        content = json.loads((ROOT / "configs/rental-restoration-content.json").read_text(encoding="utf-8"))
        faq = [json.loads(x.string) for x in self.s.select('script[type="application/ld+json"]') if '"FAQPage"' in x.string][0]
        self.assertEqual([q["name"] for q in faq["mainEntity"]], [f["q"] for f in content["faq"]])
        for marker in ("SEO_META", "ARTICLE_JSON_LD", "FAQ_JSON_LD", "ADSENSE_TAG", "GA_TAG", "FIRST_VIEW_HEAD", "RESEARCH_CONDITIONS", "CLASSROOM", "ARTICLE_TRUST"):
            self.assertEqual(self.html.count(f"<!-- {marker}_START -->"), 1, marker)
            self.assertEqual(self.html.count(f"<!-- {marker}_END -->"), 1, marker)

    def test_split_counts_come_from_public_data(self):
        keys = type_page.KEYS
        named = [i for i in PUBLIC["issues"] if i["kind"] == "named"]
        rows = self.s.select("#split ul.stack > li")
        self.assertEqual(len(rows), 1 + len(named))
        total = [0] * 4
        for row, issue in zip(rows[1:], named):
            counts = [next(x["count"] for x in issue["stances"] if x["label"] == k) for k in keys]
            label = row.select_one(".sbar")["aria-label"]
            self.assertEqual(label, f"{type_page.ROWNAME[issue['id']]} {issue['count']}件。" + "、".join(f"{k}{c}件" for k, c in zip(keys, counts)))
            self.assertEqual(row.select_one(".nm a")["href"], f"#issue-{issue['id']}")
            few = issue["count"] < type_page.FEW
            self.assertEqual("割合なし" in row.select_one(".nm small").text, few)  # 15件未満の疑問は割合を出さない
            self.assertEqual(bool(row.select_one("em")) and "%" in row.select_one("em").text, not few)
        for issue in PUBLIC["issues"]:
            for k, key in enumerate(keys):
                total[k] += next(x["count"] for x in issue["stances"] if x["label"] == key)
        self.assertEqual(sum(total), PUBLIC["opinion_count"])
        self.assertIn(f"{PUBLIC['opinion_count']}件", rows[0].select_one(".nm small").text)

    def test_few_threshold_matches_builder(self):
        self.assertEqual(type_page.FEW, build.FEW)

    def test_vote_ids_and_first_view_script(self):
        vote = self.s.select_one("#vote .fv-vote")
        self.assertEqual(vote["data-fv-topic"], "rental-restoration-stance-v1")
        buttons = vote.select("button[data-fv-choice]")
        self.assertEqual([b["data-fv-choice"] for b in buttons], ["0", "1", "2", "3"])
        self.assertTrue(vote.select_one(".fv-msg"))
        self.assertTrue(self.s.select_one("script[src^='first-view.js']"))
        self.assertTrue(self.s.select_one("script[src^='vote-store.js']"))
        self.assertTrue(self.s.select_one("#vote-section a#share-x[href*='x.com/intent']"))
        self.assertTrue(self.s.select_one("#vote-section button#vote-redo-btn"))
        self.assertIn("vote-redo-btn", self.html[self.html.index("</footer>"):])  # やり直しボタンの動き
        for card in self.s.select("#top-reasons article.fv-reason"):
            self.assertIn(card["data-fv-side"], ("yes", "no"))  # 投票後に反対側へ印を付けるために first-view.js が読む

    def test_six_questions_keep_ids_counts_and_sources(self):
        content = json.loads((ROOT / "configs/rental-restoration-content.json").read_text(encoding="utf-8"))
        for q in content["questions"]:
            fold = self.s.select_one(f"#issue-{TOPIC}-{q['id']}")
            self.assertIsNotNone(fold, q["id"])
            self.assertEqual(fold.name, "details")
            self.assertEqual(fold["data-issue-panel"], f"{TOPIC}-{q['id']}")
            self.assertTrue(fold.select_one(f"#issue-count-{TOPIC}-{q['id']}"), q["id"])
            for p in q["points"]:
                self.assertIn(p, fold.get_text(), q["id"])
            for key in q["cite"]:
                self.assertTrue(fold.select_one(f'a[href="{content["sources"][key]["url"]}"]'), (q["id"], key))
        for src in content["sources"].values():
            self.assertTrue(self.s.select_one(f'#rr-sources a[href="{src["url"]}"]'), src["url"])

    def test_reason_rows_are_readable_by_first_view(self):
        import first_view  # noqa: PLC0415

        rows = first_view.reason_rows(ROOT, TOPIC, self.html)
        self.assertTrue(rows)
        for r in rows:
            self.assertTrue(r["stances"], r)
            self.assertTrue(set(r["stances"]) <= set(type_page.KEYS), r)

    def test_classroom_and_research_blocks(self):
        self.assertTrue(self.s.select_one("#bg-classroom section.classroom-section"))
        self.assertTrue(self.s.select_one("#bg-classroom button.classroom-print-btn"))
        self.assertTrue(self.s.select_one("#method #research-conditions .caution"))
        self.assertTrue(self.s.select_one("#method aside.article-trust"))

    def test_internal_anchors_resolve(self):
        ids = {e["id"] for e in self.s.select("[id]")}
        for a in self.s.select('a[href^="#"]'):
            target = a["href"][1:]
            if target:
                self.assertIn(target, ids, a["href"])

    def test_no_past_dated_promises(self):
        text = self.s.get_text(" ")
        self.assertNotIn("次回の収集予定", text)
        self.assertNotIn("更新予定", text)

    def test_related_and_article_links_point_to_indexable_pages(self):
        for a in self.s.select("#next a.related-card"):
            page = BeautifulSoup((ROOT / "docs" / a["href"]).read_text(encoding="utf-8"), "html.parser")
            self.assertFalse(page.select('meta[name="robots"][content*="noindex"]'), a["href"])

    @unittest.skipUnless(all(p.exists() for p in PRIVATE), "非公開の分類結果が無い環境（CI）では、作り直しの一致は見ない")
    def test_builder_reproduces_the_committed_page(self):
        self.assertEqual(build.build(), self.html)

    @unittest.skipUnless(all(p.exists() for p in PRIVATE), "非公開の分類結果が無い環境（CI）では、作り直しの一致は見ない")
    def test_same_input_same_output(self):
        build.TYPE_LAYOUT = False
        try:
            old = build.build()
        finally:
            build.TYPE_LAYOUT = True
        self.assertNotIn("content=\"type-v1\"", old)
        self.assertEqual(type_page.render(old, ROOT), type_page.render(old, ROOT))
        self.assertEqual(type_page.render(old, ROOT), self.html)


class StructureGuardTests(unittest.TestCase):
    """入力のページの形が変わったとき、古い結論を出さずに止まる。"""

    def test_stops_on_a_page_without_the_expected_parts(self):
        with self.assertRaises(ValueError):
            type_page.render("<html><head></head><body><main></main></body></html>", ROOT)


if __name__ == "__main__":
    unittest.main()
