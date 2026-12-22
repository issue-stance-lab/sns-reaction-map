"""消費税減税ページを型（docs/site-type.css）の並びに組み直した結果（scripts/consumption_tax_type_page.py）を固定する。

見本と反映の記録は 調査/2026-12-21_消費税の見本/説明.md と 調査/2026-12-22_消費税の反映記録.md。守ることは3つ。
1. 並び：問い→分かれ方→投票→両側の一番多い理由→制度→論点→資料との照合→推移→調査方法→次の疑問。同じ内容は1回だけ
2. 壊さないもの：題名・説明・canonical・構造化データ・投票のID・出典・他のページから張られた#アンカー・件数・成立済みの表記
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

from scripts import build_consumption_tax_redesign as redesign
from scripts import consumption_tax_layout as layout
from scripts import consumption_tax_type_page as type_page

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "consumption-tax-cut-reaction-map.html"
SOURCE = ROOT / layout.SOURCE
TOPIC = "consumption-tax-cut"
PUBLIC = json.loads((ROOT / "data/public/themes/consumption-tax-cut.json").read_text(encoding="utf-8"))
SECTIONS = ["first-view", "split", "vote", "top-reasons", "system", "consumption-tax-cut-reading", "check", "trend", "method", "next"]


class TypePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = PAGE.read_text(encoding="utf-8")
        cls.s = BeautifulSoup(cls.html, "html.parser")
        cls.src = BeautifulSoup(SOURCE.read_text(encoding="utf-8"), "html.parser")

    @classmethod
    def intermediate(cls) -> str:
        """型に組み直す前（旧デザイン）のページ。"""
        if getattr(cls, "_intermediate", None) is None:
            with tempfile.TemporaryDirectory() as temp:
                redesign.TYPE_LAYOUT = False
                try:
                    redesign.build(layout.source_for_refresh(ROOT), Path(temp), "release")
                finally:
                    redesign.TYPE_LAYOUT = True
                cls._intermediate = (Path(temp) / redesign.PAGE).read_text(encoding="utf-8")
        return cls._intermediate

    def test_head_tags_are_closed_so_every_bs4_reads_the_same(self):
        # <link> を閉じないまま bs4 に通すと、版（4.14 と 4.15）で出力が変わり、公開ページと生成結果が食い違う（免許返納で2026-12-19に発生）
        head = self.html[: self.html.index("</head>")]
        outside = re.sub(r"<(script|style)\b.*?</\1>", "", head, flags=re.S)
        self.assertEqual(re.findall(r"<(?:link|meta)\b[^>]*[^/]>", outside), [])
        self.assertNotIn("</link>", self.html)

    def test_marked_as_type_page_and_keeps_layout_marker(self):
        self.assertIn('name="consumption-tax-type"', self.html)
        self.assertIn('name="consumption-tax-layout"', self.html)  # 更新経路（consumption_tax_layout.py）が新デザインの印として見る

    def test_order_of_sections(self):
        positions = [self.html.index(f'id="{i}"') for i in SECTIONS]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(len(self.s.select("h1")), 1)

    def test_first_screen_has_question_answer_split_and_vote(self):
        first = self.html[: self.html.index('id="top-reasons"')]
        for needle in ("消費税減税は", "2027年4月1日から2年間、食料品は1%になります。", "外食と酒は10%のまま。", 'id="split"',
                       'data-fv-topic="consumption-tax-cut-stance-v1"'):
            self.assertIn(needle, first)
        self.assertIn("世論調査ではありません", self.s.select_one("#split").get_text())

    def test_enacted_status_is_kept(self):
        # 12月14日の成立（参議院の投票 賛成126・反対117）は、冒頭に残す
        answer = self.s.select_one("#cto-answer").get_text()
        self.assertIn("法律は成立", answer)
        for needle in ("12月14日", "賛成126・反対117"):
            self.assertIn(needle, answer)
        self.assertIn("法律の成立（12月14日）より前に集めた投稿です", self.s.select_one("#split").get_text())

    def test_title_description_canonical_and_structured_data_are_unchanged(self):
        # 公開ページの題名・説明は検索の計測中なので変えない。元HTML（data/page-sources）の値と同じで、構造化データの Article もそのまま残る
        before, after = self.src, self.s
        self.assertEqual(after.title.string, before.title.string)
        self.assertEqual(after.title.string, "消費税減税はいつから？食料品1％・財源と賛成・反対の理由｜SNS反応まっぷ")
        for sel in ('meta[name="description"]', 'link[rel="canonical"]'):
            self.assertEqual(str(after.select_one(sel)), str(before.select_one(sel)), sel)
        self.assertEqual([str(m) for m in after.select('meta[property^="og:"], meta[name^="twitter:"]')],
                         [str(m) for m in before.select('meta[property^="og:"], meta[name^="twitter:"]')])
        self.assertEqual(after.select_one('link[rel="canonical"]')["href"], "https://sns-reaction-map.jp/consumption-tax-cut-reaction-map.html")
        self.assertEqual(after.select('meta[name="robots"]'), [])
        self.assertIn("法律は2026年12月14日に成立し", after.select_one('meta[name="description"]')["content"])
        lds = [sc.string.strip() for sc in after.select('script[type="application/ld+json"]')]
        self.assertEqual({json.loads(x)["@type"] for x in lds}, {"Article", "FAQPage", "BreadcrumbList"})
        self.assertIn(before.select_one('script[type="application/ld+json"]').string.strip(), lds)

    def test_faq_json_ld_questions_and_answers_are_visible(self):
        faq = next(json.loads(sc.string) for sc in self.s.select('script[type="application/ld+json"]') if '"FAQPage"' in sc.string)
        body = re.sub(r"\s+", "", self.s.body.get_text())
        for q in faq["mainEntity"]:
            self.assertIn(re.sub(r"\s+", "", q["name"]), body, q["name"])
            self.assertIn(re.sub(r"\s+", "", q["acceptedAnswer"]["text"])[:40], body, q["name"])

    def test_counts_match_public_json(self):
        n, c = int(PUBLIC["opinion_count"]), int(PUBLIC["collected_count"])
        self.assertEqual((n, c), (7995, 9415))
        text = self.s.select_one("#split").get_text()
        self.assertIn(f"{n:,}件", text)
        self.assertIn(f"{c:,}件", text)
        for issue in PUBLIC["issues"]:
            self.assertIn(f"{int(issue['count']):,}件", self.s.find(id="issue-" + issue["id"]).get_text())

    def test_vote_contract_is_unchanged(self):
        old = BeautifulSoup(self.intermediate(), "html.parser")  # 型に組み直す前（旧デザイン）のページ
        q1 = self.s.select_one(".fv-vote")
        self.assertEqual(q1["data-fv-topic"], "consumption-tax-cut-stance-v1")
        self.assertEqual([b["data-fv-choice"] for b in q1.select("button")], ["0", "1", "2", "3"])
        self.assertEqual([b["data-fv-against"] for b in q1.select("button")], ["no", "no", "yes", ""])
        # 2問目：旧ページと同じ topic・同じ要素ID・送信の計算式・同じ投票後の比べ表
        q2 = self.s.select_one("#vote-section")
        self.assertEqual(q2["data-vote-topic"], "consumption-tax-cut-issue-stance-v1")
        self.assertEqual(q2["data-vote-topic"], old.select_one("#vote-section")["data-vote-topic"])
        for i in ("vote-step1", "vote-step2", "vote-issue-btns", "vote-stance-btns", "vote-result", "vote-redo-btn",
                  "vote-position-label", "vote-position-text", "share-x", "tax-vote-comparison", "tax-vote-templates"):
            self.assertIsNotNone(self.s.find(id=i), i)
        self.assertEqual(str(old.select_one("#vote-result")), str(self.s.select_one("#vote-result")))  # 投票後の表示は一字も変えない
        self.assertEqual(len(self.s.select("#tax-vote-templates template")), 7)
        self.assertIn("choiceIdx:CHOICES[issue.id][stance.id]", self.html)
        for name in ("vote-config.js", "vote-store.js", "first-view.js", "topic-modern.js"):
            self.assertIn(f'src="{name}', self.html)
        # 2問目の選択肢（7論点・4立場）は旧ページと同じ並び
        js_old = next(sc.string for sc in old.select("script") if sc.string and "var VOTE_ISSUES=" in sc.string)
        js_new = next(sc.string for sc in self.s.select("script") if sc.string and "var VOTE_ISSUES=" in sc.string)
        self.assertEqual(js_old, js_new)

    def test_old_anchors_still_land(self):
        ids = {e["id"] for e in self.s.select("[id]")}
        for anchor in ["issue-consumption-tax-cut-" + k for k in ("political-trust", "scope", "effect", "finance-welfare", "alternatives",
                                                                  "business-burden", "other")] + [
                "consumption-tax-cut-trend-panel-stance", "consumption-tax-cut-trend-panel-issue", "modes", "bg-timeline", "cto-calc", "tax-faq"]:
            self.assertIn(anchor, ids)
        alias = re.search(r"const aliases=(\{.*?\}),prefixes=", self.html, re.S)
        mapping = json.loads(alias.group(1))
        for old_id, new_id in mapping.items():
            self.assertIn(new_id, ids, f"{old_id} → {new_id}")
        # 旧ページ（型に組み直す前）にあって今は無い id は、行き先の読み替え表に載っている
        old_ids = {e["id"] for e in BeautifulSoup(self.intermediate(), "html.parser").select("[id]")}
        gone = sorted(i for i in old_ids - ids if i not in mapping)
        self.assertEqual([i for i in gone if i.startswith(("cto-", "fr-h-", "fr-r-", "consumption-tax-cut-trend", "cap-"))], [])
        for old_id, new_id in {"cto-count": "split", "tax-open": "first-view", "cto-steps": "bg-timeline",
                               "fr-h-consumption-tax-cut-effect": "issue-consumption-tax-cut-effect"}.items():
            self.assertEqual(mapping.get(old_id), new_id, old_id)

    def test_links_from_other_pages_resolve(self):
        ids = {e["id"] for e in self.s.select("[id]")}
        found = 0
        for page in list((ROOT / "docs").rglob("*.html")):
            if page == PAGE:
                continue
            for m in re.finditer(r"consumption-tax-cut-reaction-map\.html#([A-Za-z0-9_%.\-]+)", page.read_text(encoding="utf-8")):
                found += 1
                self.assertIn(m.group(1), ids, f"{page.name} → #{m.group(1)}")
        _ = found  # いまは他のページからの # 付きリンクは無い。増えたとき、行き先が無いまま公開しないための検査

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
            text = (ROOT / "docs" / href.split("#")[0]).read_text(encoding="utf-8")
            self.assertNotIn('content="noindex', text, href)
            self.assertNotIn('http-equiv="refresh"', text, href)
        links = [a["href"] for a in nxt.select("a[href]")]
        self.assertEqual(len(nxt.select("#related-topics .related-card")), 3)
        self.assertTrue(any(h.endswith("#entries") for h in links))

    def test_removed_items_stay_removed_and_duplicates_are_not_shown(self):
        self.assertEqual(len(self.s.select('[id="vote-section"]')), 1)
        self.assertEqual(len(self.s.select(".cto-count, .cto-calc, .cto-steps, .cto-answer, .fv-around, .fv-tabs, .fr-glance")), 0)
        self.assertEqual(len(self.s.select("#consumption-tax-cut-trend, .trend-play, .trend-share-item")), 0)
        self.assertNotIn("topic-modern.css", self.html)
        self.assertNotIn("first-view.css", self.html)
        # 結論（2027年4月1日から2年間、食料品は1%）は冒頭の1か所だけ
        self.assertEqual(self.s.get_text().count("2027年4月1日から2年間、食料品は1%になります。"), 1)

    def test_no_expired_collection_schedule_is_shown(self):
        # 収集の予定日（12月9日）は基準日（12月15日）より前に過ぎている。「次の更新予定は12月9日」とは出さない
        self.assertNotIn("12月9日", self.html)
        self.assertNotIn("次の更新予定", self.s.get_text())
        text = self.s.get_text()
        self.assertIn("集計の更新は2026年12月2日。", text)
        self.assertIn("12月3日以降の投稿（まだ集めていません）。", text)

    def test_schedule_sentence_is_dropped_only_when_its_date_has_passed(self):
        past = "集計の更新は2026年12月2日。次の更新予定は12月9日です。"
        future = "集計の更新は2026年12月2日。次の更新予定は12月23日です。"
        self.assertEqual(type_page.drop_stale_schedule(past, "2026-12-15"), "集計の更新は2026年12月2日。")
        self.assertEqual(type_page.drop_stale_schedule(future, "2026-12-15"), future)
        self.assertEqual(type_page.drop_stale_schedule("12月3日以降の投稿。次の収集は12月9日の予定です。", "2026-12-15"),
                         "12月3日以降の投稿（まだ集めていません）。")
        self.assertEqual(type_page.drop_stale_schedule("12月3日以降の投稿。次の収集は1月6日の予定です。", "2026-12-15"),
                         "12月3日以降の投稿。次の収集は1月6日の予定です。")  # 年をまたぐ先の予定は残す

    def test_schedule_year_is_read_nearest_to_the_base_date(self):
        # 年は書かれていない。1月の基準日に前年12月の予定が出ても、翌年12月とは読まない
        self.assertEqual(type_page.drop_stale_schedule("投稿。次の収集は12月9日の予定です。", "2027-01-05"),
                         "投稿（まだ集めていません）。")
        self.assertEqual(type_page.drop_stale_schedule("投稿。次の更新予定は12月9日です。", "2026-12-15"), "投稿。")
        self.assertEqual(type_page.drop_stale_schedule("投稿。次の集計は12月9日に行う予定です。", "2026-12-15"), "投稿。")

    def test_no_page_text_promises_a_date_that_has_passed(self):
        import re
        base = type_page.date.fromisoformat("2026-12-15")
        for m in re.finditer(r"次の(?:更新|収集|集計)[^。]*?(\d+)月(\d+)日[^。]*。", self.s.get_text()):
            d = type_page.date(base.year, int(m[1]), int(m[2]))
            self.assertGreater(d, base, m[0])

    def test_stance_definition_is_kept_once(self):
        text = self.s.get_text()
        self.assertEqual(text.count("立場の判定は投稿全体の論調によるもので"), 1)
        self.assertIn("条件付き賛成・政府案に不満」は、減税に賛成しつつ", text)

    def test_calculator_has_no_leftover_switch_wording(self):
        text = self.s.find(id="cto-calc").get_text()
        self.assertNotIn("切り替わります", text)
        self.assertIn("買い方ごとの税抜1,000円の買い物の税込額を、下の表に並べています。", text)
        self.assertEqual(len(self.s.find(id="cto-calc").select("h3")), 0)

    def test_deep_link_to_issue_panel_is_not_swallowed(self):
        # 旧ページの論点ボタンを動かす仕組みが、直リンクの行き先を奪わない（人の操作ではない押下だけ止める）
        self.assertIn("ev.isTrusted", self.html)
        self.assertIn("el.scrollIntoView()", self.html)

    def test_first_view_does_not_reapply_to_type_page(self):
        from scripts import first_view
        self.assertEqual(first_view.apply(self.html, TOPIC, ROOT), self.html)

    def test_reasons_show_four_then_fold(self):
        panels = self.s.select("details.issue-panel")
        self.assertEqual(len(panels), 7)
        for panel in panels:
            shown = panel.select("details.rs")
            rest = panel.select("details.rest details.rs")
            if rest:
                self.assertEqual(len(shown) - len(rest), 4, panel["id"])
            self.assertTrue(panel.has_attr("data-issue-panel"))
            self.assertFalse(panel.has_attr("open"))  # 折りたたんで文字量を減らす
        # 理由を公開していない3論点は、そう書く
        for key in ("political-trust", "finance-welfare", "other"):
            self.assertIn("理由は未公開です", self.s.find(id=f"issue-{TOPIC}-{key}").get_text())

    def test_claims_veins_checks_and_sunk_items_are_each_shown_once(self):
        check = self.s.select_one("#check")
        self.assertEqual(len(check.select("[data-claim]")), len(PUBLIC["claim_verification"]["claims"]))
        self.assertEqual(len(check.select("[data-sunk]")), len(PUBLIC["ocean_layer"]["sunk_continents"]))
        self.assertEqual(len(check.select("[data-vein]")), len(PUBLIC["ocean_layer"]["veins"]))
        for attr in ("data-claim", "data-sunk", "data-vein", "data-check"):
            values = [e[attr] for e in check.select(f"[{attr}]")]
            self.assertEqual(len(values), len(set(values)), attr)

    def test_x_posts_load_only_from_original_posts_fold(self):
        for embed in self.s.select(".x-embed"):
            self.assertIsNotNone(embed.find_parent("details", class_="original-posts"))
            self.assertIsNotNone(embed.find_parent("details", class_="issue-panel"))
        self.assertFalse(re.findall(r'<(?:blockquote|iframe)[^>]*(?:twitter|x\.com)', self.html))

    def test_type_css_is_only_read_by_this_page(self):
        for page in (ROOT / "docs").glob("*.html"):
            text = page.read_text(encoding="utf-8")
            if page.name == PAGE.name:
                self.assertIn("consumption-tax-type.css", text)
                self.assertIn("site-type.css", text)
            else:
                self.assertNotIn("consumption-tax-type.css", text, page.name)

    def test_planet_markers_and_fold_stay(self):
        self.assertIn("<!-- PLANET_SECTION_START -->", self.html)
        self.assertIn("<!-- CLASSROOM_START -->", self.html)
        self.assertIn("<!-- ARTICLE_TRUST_START -->", self.html)
        self.assertEqual(len(self.s.select("#planet-fold #planet-block")), 1)
        self.assertIn("window.PLANET_DATA=", self.html)
        self.assertIn("window.ConsumptionTaxReading=", self.html)
        self.assertIn("window.ConsumptionTaxMap", self.html)

    def test_build_is_repeatable_and_matches_published_page(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            redesign.build(layout.source_for_refresh(ROOT), out / "a", "release")
            redesign.build(layout.source_for_refresh(ROOT), out / "b", "release")
            a = (out / "a" / redesign.PAGE).read_text(encoding="utf-8")
            self.assertEqual(a, (out / "b" / redesign.PAGE).read_text(encoding="utf-8"))
            self.assertEqual(a, self.html)

    def test_conclusion_comes_from_config_and_stops_when_its_basis_changes(self):
        from scripts import first_view
        config = json.loads((ROOT / "configs/first-view.json").read_text(encoding="utf-8"))["themes"][TOPIC]
        self.assertIn(config["status"]["text"].split("。")[0][:10], self.s.select_one("#cto-answer").get_text())
        intermediate = self.intermediate()
        self.assertEqual(type_page.render(intermediate, ROOT, "release", "2026-12-15"), self.html)
        with mock.patch.object(first_view, "fact_mismatches", return_value=["成立の日付が変わりました"]):
            with self.assertRaisesRegex(ValueError, "結論の根拠"):
                type_page.render(intermediate, ROOT, "release", "2026-12-15")

    def test_preview_has_noindex_and_no_ads(self):
        with tempfile.TemporaryDirectory() as temp:
            redesign.build(layout.source_for_refresh(ROOT), Path(temp), "preview")
            page = (Path(temp) / redesign.PAGE).read_text(encoding="utf-8")
        self.assertIn('content="noindex"', page)
        self.assertNotIn("googlesyndication", page)


if __name__ == "__main__":
    unittest.main()
