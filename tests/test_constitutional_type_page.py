"""憲法改正論議ページを型（docs/site-type.css）の並びに組み直した結果（scripts/constitutional_type_page.py）を固定する。

見本と反映の記録は 調査/2026-12-22_憲法改正の見本/説明.md と 調査/2026-12-23_憲法改正の反映記録.md。守ることは3つ。
1. 並び：問い→分かれ方→投票→両側の一番多い理由→制度→論点→資料との照合→推移→調査方法→次の疑問。同じ内容は1回だけ
2. 壊さないもの：題名・説明・canonical・構造化データ・投票のID・出典・他のページから張られた#アンカー・件数・「まだ発議前」の表記・票数の計算・山なみ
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

from scripts import build_constitutional_redesign as redesign
from scripts import constitutional_layout as layout
from scripts import constitutional_type_page as type_page

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "constitutional-amendment-reaction-map.html"
SOURCE = ROOT / layout.SOURCE
TOPIC = "constitutional-amendment"
PUBLIC = json.loads((ROOT / "data/public/themes/constitutional-amendment.json").read_text(encoding="utf-8"))
SECTIONS = ["first-view", "split", "vote", "top-reasons", "system", "constitutional-amendment-reading", "check", "trend", "method", "next"]
ISSUES = ("general", "article9", "emergency", "referendum", "procedure", "deliberation", "other")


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
        self.assertNotIn("</br>", self.html)

    def test_marked_as_type_page_and_keeps_layout_marker(self):
        self.assertIn('name="constitutional-type"', self.html)
        self.assertIn('name="constitutional-layout"', self.html)  # 更新経路（constitutional_layout.py）が新デザインの印として見る

    def test_order_of_sections(self):
        positions = [self.html.index(f'id="{i}"') for i in SECTIONS]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(len(self.s.select("h1")), 1)

    def test_first_screen_has_question_answer_split_and_vote(self):
        first = self.html[: self.html.index('id="top-reasons"')]
        for needle in ("憲法改正は", "どう決まり", "何が争点か", "憲法改正は、国会が衆参それぞれ総議員の3分の2以上の賛成で発議し", 'id="split"',
                       'data-fv-topic="constitutional-amendment-stance-v1"'):
            self.assertIn(needle, first)
        self.assertIn("世論調査ではありません", self.s.select_one("#split").get_text())

    def test_not_yet_proposed_status_is_kept_and_stays_neutral(self):
        # 発議前であること（点線の表示）を冒頭に残す。決まったように見せない
        answer = self.s.select_one("#ca-answer")
        self.assertIn("まだ発議前", answer.get_text())
        self.assertIn("pending", answer.select_one("b")["class"])
        self.assertIn("国会は改正を発議していません", answer.get_text())

    def test_title_description_canonical_and_structured_data_are_unchanged(self):
        # 公開ページの題名・説明は検索の計測中なので変えない。元HTML（data/page-sources）の値と同じで、構造化データもそのまま残る
        before, after = self.src, self.s
        self.assertEqual(after.title.string, before.title.string)
        for sel in ('meta[name="description"]', 'link[rel="canonical"]'):
            self.assertEqual(str(after.select_one(sel)), str(before.select_one(sel)), sel)
        self.assertEqual([str(m) for m in after.select('meta[property^="og:"], meta[name^="twitter:"]')],
                         [str(m) for m in before.select('meta[property^="og:"], meta[name^="twitter:"]')])
        self.assertEqual(after.select_one('link[rel="canonical"]')["href"], "https://sns-reaction-map.jp/constitutional-amendment-reaction-map.html")
        self.assertEqual(after.select('meta[name="robots"]'), [])
        lds = [sc.string.strip() for sc in after.select('script[type="application/ld+json"]')]
        self.assertEqual({json.loads(x)["@type"] for x in lds}, {"Article", "FAQPage", "BreadcrumbList"})
        self.assertIn(before.select_one('script[type="application/ld+json"]').string.strip(), lds)

    def test_faq_json_ld_questions_and_answers_are_visible(self):
        faq = next(json.loads(sc.string) for sc in self.s.select('script[type="application/ld+json"]') if '"FAQPage"' in sc.string)
        self.assertEqual(len(faq["mainEntity"]), 8)
        body = re.sub(r"\s+", "", self.s.body.get_text())
        for q in faq["mainEntity"]:
            self.assertIn(re.sub(r"\s+", "", q["name"]), body, q["name"])
            self.assertIn(re.sub(r"\s+", "", q["acceptedAnswer"]["text"])[:40], body, q["name"])

    def test_counts_match_public_json(self):
        n, c = int(PUBLIC["opinion_count"]), int(PUBLIC["collected_count"])
        self.assertEqual((n, c), (3125, 3572))
        text = self.s.select_one("#split").get_text()
        self.assertIn(f"{n:,}件", text)
        self.assertIn(f"{c:,}件", text)
        for issue in PUBLIC["issues"]:
            self.assertIn(f"{int(issue['count']):,}件", self.s.find(id="issue-" + issue["id"]).get_text())

    def test_vote_contract_is_unchanged(self):
        old = BeautifulSoup(self.intermediate(), "html.parser")  # 型に組み直す前（旧デザイン）のページ
        q1 = self.s.select_one(".fv-vote")
        self.assertEqual(q1["data-fv-topic"], "constitutional-amendment-stance-v1")
        self.assertEqual([b["data-fv-choice"] for b in q1.select("button")], ["0", "1", "2", "3"])
        self.assertEqual([b["data-fv-against"] for b in q1.select("button")], ["no", "", "yes", ""])
        old_q1 = old.select_one(".fv-vote")
        self.assertEqual([(b["data-fv-choice"], b["data-fv-against"], b.get_text()) for b in q1.select("button")],
                         [(b["data-fv-choice"], b["data-fv-against"], b.get_text()) for b in old_q1.select("button")])
        # 2問目：旧ページと同じ topic・同じ要素ID・送信の計算式
        q2 = self.s.select_one("#vote-section")
        self.assertEqual(q2["data-vote-topic"], "constitutional-amendment-issue-stance-v1")
        self.assertEqual(q2["data-vote-topic"], old.select_one("#vote-section")["data-vote-topic"])
        for i in ("vote-step1", "vote-step2", "vote-issue-btns", "vote-stance-btns", "vote-result"):
            self.assertIsNotNone(self.s.find(id=i), i)
        self.assertIsNotNone(q2.select_one(".vote-storage-note"))  # vote-store.js が文を入れる入れ物（無いと作ろうとして失敗する）
        self.assertEqual(str(old.select_one("#vote-result")), str(self.s.select_one("#vote-result")))
        self.assertIn("choiceIdx:selected*stances.length+stanceIndex", self.html)
        js_old = next(sc.string for sc in old.select("script") if sc.string and "const TOPIC='constitutional-amendment-issue-stance-v1'" in sc.string)
        js_new = next(sc.string for sc in self.s.select("script") if sc.string and "const TOPIC='constitutional-amendment-issue-stance-v1'" in sc.string)
        # 投票後のカード用の合図1行（minority_card_lib）だけが増える。送信の計算式・保存は同じ
        js_new = js_new.replace("document.dispatchEvent(new CustomEvent('constitutional-amendment-vote:result',{detail:{issueIdx:issueIndex}}));", "")
        self.assertEqual(js_old, js_new)
        for name in ("vote-config.js", "vote-store.js", "first-view.js", "topic-modern.js"):
            self.assertIn(f'src="{name}', self.html)

    def test_referendum_calculator_is_kept_and_uses_the_original_formula(self):
        calc = self.s.select_one("#referendum-calculation")
        self.assertIsNotNone(calc)
        for i in ("vote-yes", "vote-no", "vote-invalid", "ballot-bars", "diagram-yes", "diagram-no", "diagram-invalid", "cav-vote-result"):
            self.assertIsNotNone(calc.find(id=i), i)
        self.assertEqual([calc.find(id=k)["value"] for k in ("vote-yes", "vote-no", "vote-invalid")], ["51", "49", "10"])
        self.assertIsNotNone(calc.find_parent("details", id="referendum-block"))
        original = (ROOT / "scripts/constitutional_redesign/visual-guide.js").read_text(encoding="utf-8")
        formula = "(100 * yes / total).toFixed(1)"
        self.assertIn(formula, original)
        self.assertIn(formula, self.html)
        self.assertIn("承認条件を満たします。", self.html)
        # 図解ガイドの検索・絞り込みは型のページに無い部品を触るので、持ってこない
        self.assertNotIn(".cav-search", self.html)
        self.assertNotIn("data-cav-mode", self.html)

    def test_old_anchors_still_land(self):
        ids = {e["id"] for e in self.s.select("[id]")}
        for anchor in ["issue-constitutional-amendment-" + k for k in ISSUES] + [
                "comparison", "article9-dossier-defense", "referendum-calculation", "gallery", "planet-fold", "bg-timeline", "bg-classroom"]:
            self.assertIn(anchor, ids)
        alias = re.search(r"const aliases=(\{.*?\}),prefixes=", self.html, re.S)
        mapping = json.loads(alias.group(1))
        for old_id, new_id in mapping.items():
            self.assertIn(new_id, ids, f"{old_id} → {new_id}")
        # 旧ページ（型に組み直す前）にあって今は無い id は、行き先の読み替え表に載っている
        old_ids = {e["id"] for e in BeautifulSoup(self.intermediate(), "html.parser").select("[id]")}
        prefixes = re.search(r"prefixes=(\[.*?\])", self.html).group(1)
        prefixes = json.loads(prefixes)
        gone = sorted(i for i in old_ids - ids if i not in mapping and not any(i.startswith(p) for p in prefixes))
        self.assertEqual(gone, [])
        for old_id, new_id in {"ca-open": "first-view", "fv-related": "next", "cap-trend": "trend", "detail-data": "method",
                               "process": "ca-open-procedure", "bg-faq": "ca-faq",
                               "fr-h-constitutional-amendment-emergency": "issue-constitutional-amendment-emergency"}.items():
            self.assertEqual(mapping.get(old_id), new_id, old_id)

    def test_bare_issue_id_urls_shared_from_the_old_page_still_open_the_panel(self):
        # 山なみは論点を選ぶと、アドレスを #constitutional-amendment-article9 の形に書き換える。そのアドレスを開いても読書面へ行く。
        # ただし読み替え表（alias）に入れてはいけない：山なみは何も指定しない通常の表示でも自分で着地してアドレスをその形にするので、
        # 入れると誰が開いても画面が論点の欄まで動いてしまう（2026-12-24 の実測で発覚）
        mapping = json.loads(re.search(r"const aliases=(\{.*?\}),prefixes=", self.html, re.S).group(1))
        for k in ISSUES:
            self.assertNotIn(f"constitutional-amendment-{k}", mapping)
        # 山なみより前に、アドレスを #issue-… へ書き換えておく（山なみの自動着地が画面を動かすのを避ける）
        self.assertLess(self.html.index("history.replaceState(null,'','#issue-'+h)"), self.html.index("window.PLANET_DATA="))

    def test_links_from_other_pages_resolve(self):
        ids = {e["id"] for e in self.s.select("[id]")}
        mapping = json.loads(re.search(r"const aliases=(\{.*?\}),prefixes=", self.html, re.S).group(1))
        for page in list((ROOT / "docs").rglob("*.html")):
            if page == PAGE:
                continue
            for m in re.finditer(r"constitutional-amendment-reaction-map\.html#([A-Za-z0-9_%.\-]+)", page.read_text(encoding="utf-8")):
                self.assertTrue(m.group(1) in ids or m.group(1) in mapping, f"{page.name} → #{m.group(1)}")

    def test_internal_links_resolve(self):
        ids = {e["id"] for e in self.s.select("[id]")}
        for a in self.s.select("a[href]"):
            href = a["href"]
            if href == "#":
                continue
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
        self.assertEqual(len(nxt.select("#related-topics .related-card")), 8)
        self.assertTrue(any(h.endswith("#entries") for h in links))

    def test_removed_items_stay_removed_and_duplicates_are_not_shown(self):
        self.assertEqual(len(self.s.select('[id="vote-section"]')), 1)
        self.assertEqual(len(self.s.select(".cav-nav, .cav-search, .comparison-tools, .ca-open, .fv-around, .fr-tab, .tide-widget")), 0)
        self.assertNotIn("topic-modern.css", self.html)
        self.assertNotIn("first-view.css", self.html)
        ids = [e["id"] for e in self.s.select("[id]")]
        self.assertEqual(len(ids), len(set(ids)))

    def test_no_page_text_promises_a_date_that_has_passed(self):
        base = type_page.date.fromisoformat("2026-12-10")
        for m in re.finditer(r"次の(?:更新|収集|集計)[^。]*?(\d+)月(\d+)日[^。]*。", self.s.get_text()):
            d = type_page.date(base.year, int(m[1]), int(m[2]))
            self.assertGreater(d, base, m[0])

    def test_schedule_sentence_is_dropped_only_when_its_date_has_passed(self):
        past = "集計の更新は2026年12月2日。次の更新予定は12月9日です。"
        future = "集計の更新は2026年12月2日。次の更新予定は12月23日です。"
        self.assertEqual(type_page.drop_stale_schedule(past, "2026-12-15"), "集計の更新は2026年12月2日。")
        self.assertEqual(type_page.drop_stale_schedule(future, "2026-12-15"), future)
        self.assertEqual(type_page.drop_stale_schedule("12月3日以降の投稿。次の収集は12月9日の予定です。", "2026-12-15"),
                         "12月3日以降の投稿（まだ集めていません）。")
        self.assertEqual(type_page.drop_stale_schedule("投稿。次の収集は12月9日の予定です。", "2027-01-05"), "投稿（まだ集めていません）。")

    def test_deep_link_to_issue_panel_is_not_swallowed(self):
        # 旧ページの論点ボタンを動かす仕組みが、直リンクの行き先を奪わない（人の操作ではない押下だけ止める）
        self.assertIn("ev.isTrusted", self.html)
        self.assertIn("scrollIntoView({block:'start',behavior:'instant'})", self.html)
        # 山なみが読み込み時に書き換えたアドレスを、#issue-… に戻す
        self.assertIn("history.replaceState(null,'',first)", self.html)
        self.assertLess(self.html.index("const aliases="), self.html.index("var first=location.hash"))

    def test_first_view_does_not_reapply_to_type_page(self):
        from scripts import first_view
        self.assertEqual(first_view.apply(self.html, TOPIC, ROOT), self.html)

    def test_reasons_show_four_then_fold(self):
        panels = self.s.select("details.issue-panel")
        self.assertEqual(len(panels), 7)
        for panel in panels:
            shown = panel.select("details.rs")
            rest = panel.select("details.rest details.rs")
            self.assertEqual(len(shown) - len(rest), min(4, len(shown)), panel["id"])
            self.assertTrue(panel.has_attr("data-issue-panel"))
            self.assertFalse(panel.has_attr("open"))  # 折りたたんで文字量を減らす
            for row in panel.select("details.rs"):
                self.assertTrue(row["id"].startswith("fr-r-" + panel["data-issue-panel"] + "-"))  # 比較表のリンクの行き先

    def test_claims_veins_checks_and_sunk_items_are_each_shown_once(self):
        check = self.s.select_one("#check")
        self.assertEqual(len(check.select("[data-claim]")), len(PUBLIC["claim_verification"]["claims"]))
        self.assertEqual(len(check.select("[data-sunk]")), len(PUBLIC["ocean_layer"]["sunk_continents"]))
        self.assertEqual(len(check.select("[data-vein]")), len(PUBLIC["ocean_layer"]["veins"]))
        for attr in ("data-claim", "data-sunk", "data-vein", "data-check"):
            values = [e[attr] for e in check.select(f"[{attr}]")]
            self.assertEqual(len(values), len(set(values)), attr)

    def test_x_posts_load_only_from_original_posts_fold(self):
        embeds = self.s.select(".x-embed")
        self.assertEqual(len(embeds), 13)  # 旧ページと同じ（7つの論点の枠に最大2件ずつ）
        for embed in embeds:
            self.assertIsNotNone(embed.find_parent("details", class_="original-posts"))
            self.assertIsNotNone(embed.find_parent("details", class_="issue-panel"))
        self.assertFalse(re.findall(r'<(?:blockquote|iframe)[^>]*(?:twitter|x\.com)', self.html))

    def test_type_css_is_only_read_by_this_page(self):
        for page in (ROOT / "docs").glob("*.html"):
            text = page.read_text(encoding="utf-8")
            if page.name == PAGE.name:
                self.assertIn("constitutional-type.css", text)
                self.assertIn("site-type.css", text)
            else:
                self.assertNotIn("constitutional-type.css", text, page.name)

    def test_planet_markers_and_fold_stay(self):
        self.assertIn("<!-- PLANET_SECTION_START -->", self.html)
        self.assertIn("<!-- CLASSROOM_START -->", self.html)
        self.assertIn("<!-- ARTICLE_TRUST_START -->", self.html)
        self.assertEqual(len(self.s.select("#planet-fold #planet-block")), 1)
        self.assertIn("window.PLANET_DATA=", self.html)
        self.assertIn("window.ConstitutionalReading=", self.html)
        self.assertIn("setConstitutionalVoteMarker", self.html)

    def test_neutral_presentation_of_split_bars(self):
        # 帯の文字は「その行で一番多い立場」を同じ書き方で示す。慎重・反対だけを強調する書き方・色分けにしない
        rows = self.s.select("#split ul.stack > li")
        self.assertEqual(len(rows), 8)
        for li in rows:
            ems = li.select(".sbar em")
            self.assertEqual(len(ems), 1)
            self.assertRegex(ems[0].get_text(), r"^(推進 |手続き |慎重・反対 |中立 )?\d+\.\d%$")
        self.assertIn("帯の文字は、その行で一番多い立場です", self.s.get_text())

    def test_build_is_repeatable_and_matches_published_page(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            redesign.build(layout.source_for_refresh(ROOT), out / "a", "release")
            redesign.build(layout.source_for_refresh(ROOT), out / "b", "release")
            a = (out / "a" / redesign.PAGE).read_text(encoding="utf-8")
            self.assertEqual(a, (out / "b" / redesign.PAGE).read_text(encoding="utf-8"))
            self.assertEqual(a, self.html)

    @unittest.skipUnless((ROOT / "social-samples/constitutional_amendment_hermes_arena_classified.json").exists(),
                         "非公開の正典（social-samples）が無い環境（CI）では確かめられない")
    def test_rebuild_path_reproduces_the_published_page(self):
        # 新デザイン公開後に作り直す経路（constitutional_layout.rebuild）も、型の並びの同じページになる（説明文などが前の言い方に戻らない）
        self.assertFalse(layout.rebuild(ROOT, check=True))

    def test_conclusion_stops_when_its_basis_changes(self):
        from scripts import first_view
        intermediate = self.intermediate()
        self.assertEqual(type_page.render(intermediate, ROOT, "release", "2026-12-10"), self.html)
        with mock.patch.object(first_view, "fact_mismatches", return_value=["発議の段階が変わりました"]):
            with self.assertRaisesRegex(ValueError, "結論の根拠"):
                type_page.render(intermediate, ROOT, "release", "2026-12-10")

    def test_preview_has_noindex_and_no_ads(self):
        with tempfile.TemporaryDirectory() as temp:
            redesign.build(layout.source_for_refresh(ROOT), Path(temp), "preview")
            page = (Path(temp) / redesign.PAGE).read_text(encoding="utf-8")
        self.assertIn('content="noindex"', page)
        self.assertNotIn("googlesyndication", page)

    def test_provenance_stops_when_a_number_on_the_page_is_changed(self):
        from scripts import constitutional_type_provenance as prov
        self.assertIn("#split", prov.verified_selectors(self.html, ROOT))
        broken = self.html.replace("<small>改正推進の77件</small>", "<small>改正推進の78件</small>")
        self.assertNotEqual(broken, self.html)
        with self.assertRaises(ValueError):
            prov.verified_selectors(broken, ROOT)
        first_bar = re.search(r'flex:(\d+) 1 0', self.html).group(1)
        broken = self.html.replace(f"flex:{first_bar} 1 0", f"flex:{int(first_bar) + 1} 1 0", 1)
        with self.assertRaises(ValueError):
            prov.verified_selectors(broken, ROOT)

    def test_provenance_checks_table_percentages_and_trend_tables(self):
        from scripts import constitutional_type_provenance as prov
        for old, new in (
            ("<small>14.0%</small>", "<small>14.1%</small>"),   # 件数の表の割合
            ("<small>28件</small>", "<small>29件</small>"),      # 推移の立場の表の件数
            ("14.1%<small>28件</small>", "15.1%<small>28件</small>"),  # 推移の立場の表の割合
            ("22.8%<small>45件</small>", "23.8%<small>45件</small>"),  # 推移の論点の表の割合
        ):
            self.assertIn(old, self.html, old)
            with self.assertRaises(ValueError, msg=old):
                prov.verified_selectors(self.html.replace(old, new, 1), ROOT)


    def test_sentences_from_the_old_page_are_kept(self):
        text = BeautifulSoup(self.html, "html.parser").get_text(" ", strip=True)
        for sentence in (
            "国民投票の日程も決まっていません。",
            "手続き重視は、改正の中身より進め方を重く見る投稿です。",
            "立場は投稿全体の向きで分けたもので、論点の中の細かな主張とは別です。",
            "この論点では1件にしました。",
            "1件は憲法ではなく皇室典範の改正への意見で、もう1件は特定の立場の人をまとめて批判する内容です。",
        ):
            self.assertIn(sentence, text)

    def test_vote_redo_button_is_shown_after_voting(self):
        css = (ROOT / "docs/constitutional-type.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"#vote-result \.vote-result-actions button\{display:inline-flex!important")


if __name__ == "__main__":
    unittest.main()
