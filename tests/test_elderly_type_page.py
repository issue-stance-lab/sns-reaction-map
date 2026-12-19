"""高齢者免許返納ページを型（docs/site-type.css）の並びに組み直した結果（scripts/elderly_type_page.py）を固定する。

見本と反映の記録は 調査/2026-12-17_免許返納の見本/説明.md。守ることは3つ。
1. 並び：問い→分かれ方→投票→両側の一番多い理由→制度→論点→資料との照合→推移→調査方法→次の疑問。同じ内容は1回だけ
2. 壊さないもの：題名・説明・canonical・構造化データ・投票のID・出典・他のページから張られた#アンカー・件数
3. 型のCSSはこのページだけが読む（他のテーマ・トップ・記事には広げない）
"""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from unittest import mock

from bs4 import BeautifulSoup

from scripts import build_elderly_redesign as redesign
from scripts import elderly_layout as layout

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "elderly-license-revocation-reaction-map.html"
SOURCE = ROOT / layout.SOURCE
PUBLIC = json.loads((ROOT / "data/public/themes/elderly-license-revocation.json").read_text(encoding="utf-8"))
TOPIC = "elderly-license-revocation"
SECTIONS = ["first-view", "split", "vote", "top-reasons", "system", "elderly-license-revocation-reading", "check", "trend", "method", "next"]


class TypePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = PAGE.read_text(encoding="utf-8")
        cls.s = BeautifulSoup(cls.html, "html.parser")
        cls.src = BeautifulSoup(SOURCE.read_text(encoding="utf-8"), "html.parser")

    def test_head_tags_are_closed_so_every_bs4_reads_the_same(self):
        # <link> を閉じないまま bs4 に通すと、版（4.14 と 4.15）で出力が変わり、公開ページと生成結果が食い違う（2026-12-19 に CI で発生）
        head = self.html[: self.html.index("</head>")]
        outside = re.sub(r"<(script|style)\b.*?</\1>", "", head, flags=re.S)
        self.assertEqual(re.findall(r"<(?:link|meta)\b[^>]*[^/]>", outside), [])
        self.assertNotIn("</link>", self.html)

    def test_marked_as_type_page_and_keeps_layout_marker(self):
        self.assertIn('name="elderly-type"', self.html)
        self.assertIn('name="elderly-layout"', self.html)  # 更新経路（elderly_layout.py）が新デザインの印として見る

    def test_order_of_sections(self):
        positions = [self.html.index(f'id="{i}"') for i in SECTIONS]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(len(self.s.select("h1")), 1)

    def test_first_screen_has_question_answer_split_and_vote(self):
        first = self.html[: self.html.index('id="top-reasons"')]
        for needle in ("免許返納は", "全国一律の返納年齢はありません", 'id="split"', 'data-fv-topic="elderly-license-revocation-stance-v1"'):
            self.assertIn(needle, first)
        self.assertIn("世論調査ではありません", self.s.select_one("#split").get_text())

    def test_title_description_canonical_and_structured_data_are_unchanged(self):
        def head(x):
            return {
                "title": x.title.string,
                "canonical": x.select_one('link[rel="canonical"]')["href"],
                "description": x.select_one('meta[name="description"]')["content"],
                "robots": [m.get("content") for m in x.select('meta[name="robots"]')],
                "ld": [sc.string.strip() for sc in x.select('script[type="application/ld+json"]')],
            }
        before, after = head(self.src), head(self.s)
        # 元HTML（data/page-sources）には新デザインの題名の差し替え前の値が入る。公開ページの題名・説明は検索の計測中なので変えない
        self.assertIn("メリット・デメリット", after["title"])
        self.assertIn("メリットとデメリット", after["description"])
        self.assertEqual(after["canonical"], "https://sns-reaction-map.jp/elderly-license-revocation-reaction-map.html")
        self.assertEqual(after["robots"], [])
        self.assertEqual({json.loads(x)["@type"] for x in after["ld"]}, {"Article", "FAQPage", "BreadcrumbList"})
        self.assertIn(before["ld"][0], after["ld"])  # 元HTMLの Article は、そのまま残る

    def test_faq_json_ld_questions_and_answers_are_visible(self):
        faq = next(json.loads(sc.string) for sc in self.s.select('script[type="application/ld+json"]') if '"FAQPage"' in sc.string)
        body = re.sub(r"\s+", "", self.s.body.get_text())
        for q in faq["mainEntity"]:
            self.assertIn(re.sub(r"\s+", "", q["name"]), body, q["name"])
            self.assertIn(re.sub(r"\s+", "", q["acceptedAnswer"]["text"])[:40], body, q["name"])

    def test_counts_match_public_json(self):
        n, c = int(PUBLIC["opinion_count"]), int(PUBLIC["collected_count"])
        text = self.s.select_one("#split").get_text()
        self.assertIn(f"{n:,}件", text)
        self.assertIn(f"{c:,}件", text)
        for issue in PUBLIC["issues"]:
            self.assertIn(f"{int(issue['count']):,}件", self.s.find(id="issue-" + issue["id"]).get_text())

    def test_vote_contract_is_unchanged(self):
        old = BeautifulSoup(redesign.PAGE and (ROOT / SOURCE).read_text(encoding="utf-8"), "html.parser")
        q1 = self.s.select_one(".fv-vote")
        self.assertEqual(q1["data-fv-topic"], "elderly-license-revocation-stance-v1")
        self.assertEqual([b["data-fv-choice"] for b in q1.select("button")], ["0", "1", "2", "3"])
        self.assertEqual([b["data-fv-against"] for b in q1.select("button")], ["no", "no", "yes", ""])
        # 2問目：旧ページと同じ topic・同じ要素ID・送信の計算式
        q2 = self.s.select_one("#vote-section")
        self.assertEqual(q2["data-vote-topic"], old.select_one("#vote-section")["data-vote-topic"])
        for i in ("vote-step1", "vote-step2", "vote-issue-btns", "vote-stance-btns", "vote-result", "vote-redo-btn",
                  "vote-position-label", "vote-position-text", "share-x"):
            self.assertIsNotNone(self.s.find(id=i), i)
        self.assertIn("choiceIdx:selIssue*STANCES.length+stanceIdx", self.html)
        for name in ("vote-config.js", "vote-store.js", "first-view.js", "topic-modern.js"):
            self.assertIn(f'src="{name}', self.html)

    def test_old_anchors_still_land(self):
        ids = {e["id"] for e in self.s.select("[id]")}
        for anchor in ("issue-elderly-license-revocation-safety", "issue-elderly-license-revocation-mobility-rights",
                       "issue-elderly-license-revocation-assessment", "issue-elderly-license-revocation-alternative-transport",
                       "issue-elderly-license-revocation-voluntary-return", "elo-ages", "elo-faq", "elo-steps"):
            self.assertIn(anchor, ids)
        alias = re.search(r"const aliases=(\{.*?\}),prefixes=", self.html, re.S)
        for old_id, new_id in json.loads(alias.group(1)).items():
            self.assertIn(new_id, ids, f"{old_id} → {new_id}")

    def test_internal_links_resolve(self):
        ids = {e["id"] for e in self.s.select("[id]")}
        for a in self.s.select("a[href]"):
            href = a["href"]
            if href == "#":
                continue  # Xで共有のリンク。投票後にJSが行き先を入れる
            if href.startswith("#"):
                self.assertIn(href[1:], ids, href)
            elif not href.startswith(("http", "mailto:")):
                self.assertTrue((ROOT / "docs" / href.split("#")[0].split("?")[0]).exists() or href.startswith("./"), href)

    def test_next_section_links_only_indexable_pages(self):
        nxt = self.s.select_one("#next")
        for a in nxt.select("a[href]"):
            href = a["href"]
            if href.startswith(("http", "./")):
                continue
            target = (ROOT / "docs" / href.split("#")[0])
            text = target.read_text(encoding="utf-8")
            self.assertNotIn('content="noindex', text, href)
            self.assertNotIn('http-equiv="refresh"', text, href)
        links = [a["href"] for a in nxt.select("a[href]")]
        self.assertNotIn("articles/driving-history-certificate.html", links)
        self.assertNotIn("articles/support-car-license.html", links)
        self.assertEqual(len(nxt.select("#related-topics .related-card")), 3)
        self.assertTrue(any(h.endswith("#entries") for h in links))

    def test_removed_items_stay_removed_and_duplicates_are_not_shown(self):
        self.assertIsNone(self.s.find(id="findings"))  # 「理由でどう変わる？」
        self.assertEqual(len(self.s.select(".elo-ruler")), 0)
        self.assertEqual(len(self.s.select("details#elo-ages")), 0)
        self.assertEqual(len(self.s.select('[id="vote-section"]')), 1)
        self.assertEqual(self.html.count("年齢より先に、返納後の足を一緒に決めます。"), 0)
        self.assertNotIn("topic-modern.css", self.html)
        self.assertNotIn("first-view.css", self.html)

    def test_first_view_does_not_reapply_to_type_page(self):
        from scripts import first_view
        self.assertEqual(first_view.apply(self.html, TOPIC, ROOT), self.html)

    def test_reasons_show_four_then_fold(self):
        for panel in self.s.select("details.issue-panel"):
            shown = panel.select("details.rs")
            rest = panel.select("details.rest details.rs")
            if rest:
                self.assertEqual(len(shown) - len(rest), 4, panel["id"])
            self.assertTrue(panel.has_attr("data-issue-panel"))
            self.assertFalse(panel.has_attr("open"))  # 折りたたんで文字量を減らす

    def test_x_posts_load_only_from_original_posts_fold(self):
        for embed in self.s.select(".x-embed"):
            self.assertIsNotNone(embed.find_parent("details", class_="original-posts"))
            self.assertIsNotNone(embed.find_parent("details", class_="issue-panel"))
        self.assertFalse(re.findall(r'<(?:blockquote|iframe)[^>]*(?:twitter|x\.com)', self.html))

    def test_type_css_is_only_read_by_this_page(self):
        for page in (ROOT / "docs").glob("*.html"):
            text = page.read_text(encoding="utf-8")
            if page.name == PAGE.name:
                self.assertIn("elderly-type.css", text)
                self.assertIn("site-type.css", text)
            else:
                self.assertNotIn("elderly-type.css", text, page.name)

    def test_planet_markers_and_fold_stay(self):
        self.assertIn("<!-- PLANET_SECTION_START -->", self.html)
        self.assertEqual(len(self.s.select("#planet-fold #planet-block")), 1)
        self.assertIn("window.PLANET_DATA=", self.html)
        self.assertNotIn("ElderlyReading.select(", self.html.split("window.ElderlyReading")[0])

    def test_build_is_repeatable_and_matches_published_page(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            redesign.build(layout.source_for_refresh(ROOT), out / "a", "release", as_of=PUBLIC["updated_on"])
            redesign.build(layout.source_for_refresh(ROOT), out / "b", "release", as_of=PUBLIC["updated_on"])
            a = (out / "a" / redesign.PAGE).read_text(encoding="utf-8")
            self.assertEqual(a, (out / "b" / redesign.PAGE).read_text(encoding="utf-8"))
            self.assertEqual(a, self.html)

    def test_conclusion_comes_from_config_and_stops_when_its_basis_changes(self):
        from scripts import elderly_type_page, first_view
        config = json.loads((ROOT / "configs/first-view.json").read_text(encoding="utf-8"))["themes"][TOPIC]
        self.assertIn(config["status"]["text"], self.s.select_one("#elo-answer").get_text())
        with tempfile.TemporaryDirectory() as temp:
            redesign.TYPE_LAYOUT = False
            try:
                redesign.build(layout.source_for_refresh(ROOT), Path(temp), "release", as_of=PUBLIC["updated_on"])
            finally:
                redesign.TYPE_LAYOUT = True
            intermediate = (Path(temp) / redesign.PAGE).read_text(encoding="utf-8")
        self.assertEqual(elderly_type_page.render(intermediate, ROOT, "release"), self.html)
        with mock.patch.object(first_view, "fact_mismatches", return_value=["70歳の節目が変わりました"]):
            with self.assertRaisesRegex(ValueError, "結論の根拠"):
                elderly_type_page.render(intermediate, ROOT, "release")

    def test_preview_has_noindex_and_no_ads(self):
        with tempfile.TemporaryDirectory() as temp:
            redesign.build(layout.source_for_refresh(ROOT), Path(temp), "preview", as_of=PUBLIC["updated_on"])
            page = (Path(temp) / redesign.PAGE).read_text(encoding="utf-8")
        self.assertIn('content="noindex"', page)
        self.assertNotIn("googlesyndication", page)


if __name__ == "__main__":
    unittest.main()
