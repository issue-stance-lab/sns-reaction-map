"""生成AIと著作権ページを型（docs/site-type.css）の並びに組み直した結果（scripts/ai_copyright_type_page.py）を固定する。

見本と反映の記録は 調査/2026-12-23_生成AIと著作権の見本/説明.md と 調査/2026-12-24_生成AIと著作権の反映記録.md。守ることは3つ。
1. 並び：問い→分かれ方→投票→立場ごとの一番多い理由→資料→論点（山なみ・論点の欄）→資料との照合→推移→調査方法→次の疑問。同じ内容は1回だけ
2. 壊さないもの：題名・説明・canonical・構造化データ・投票のID・出典・他のページから張られた#アンカー・件数・「確定判例は未確認」の表記・山なみ・Xの埋め込み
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

from scripts import ai_copyright_layout as layout
from scripts import ai_copyright_type_page as type_page
from scripts import build_ai_copyright_redesign as redesign

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "ai-copyright-reaction-map.html"
SOURCE = ROOT / layout.SOURCE
TOPIC = "ai-copyright"
PUBLIC = json.loads((ROOT / "data/public/themes/ai-copyright.json").read_text(encoding="utf-8"))
SECTIONS = ["first-view", "split", "vote", "top-reasons", "system", "ai-copyright-reading", "check", "trend", "method", "next"]
ISSUES = ("learning-data", "user-ethics", "legal-framework", "creator-rights", "generated-work-rights", "tech-promotion", "other")
PRIVATE = ROOT / "social-samples/ai-copyright_hermes_classified.json"


def _old_page() -> str:
    """型に組み直す前（旧デザイン）のページ。"""
    with tempfile.TemporaryDirectory() as temp:
        redesign.TYPE_LAYOUT = False
        try:
            redesign.build(layout.source_for_refresh(ROOT), Path(temp), "release")
        finally:
            redesign.TYPE_LAYOUT = True
        return (Path(temp) / redesign.PAGE).read_text(encoding="utf-8")


class TypePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = PAGE.read_text(encoding="utf-8")
        cls.s = BeautifulSoup(cls.html, "html.parser")
        cls.src = BeautifulSoup(SOURCE.read_text(encoding="utf-8"), "html.parser")

    @classmethod
    def intermediate(cls) -> str:
        if getattr(cls, "_intermediate", None) is None:
            cls._intermediate = _old_page()
        return cls._intermediate

    def test_head_tags_are_closed_so_every_bs4_reads_the_same(self):
        # <link> を閉じないまま bs4 に通すと、版（4.14 と 4.15）で出力が変わり、公開ページと生成結果が食い違う（免許返納で2026-12-19に発生）
        head = self.html[: self.html.index("</head>")]
        outside = re.sub(r"<(script|style)\b.*?</\1>", "", head, flags=re.S)
        self.assertEqual(re.findall(r"<(?:link|meta)\b[^>]*[^/]>", outside), [])
        self.assertNotIn("</link>", self.html)
        self.assertNotIn("</br>", self.html)

    def test_marked_as_type_page_and_keeps_layout_marker(self):
        self.assertIn('name="ai-copyright-type"', self.html)
        self.assertIn('name="ai-copyright-layout"', self.html)  # 更新経路（ai_copyright_layout.py）が新デザインの印として見る

    def test_order_of_sections(self):
        positions = [self.html.index(f'id="{i}"') for i in SECTIONS]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(len(self.s.select("h1")), 1)

    def test_first_screen_has_question_answer_split_and_vote(self):
        first = self.html[: self.html.index('id="top-reasons"')]
        for needle in ('id="aic-answer"', 'id="split"', 'data-fv-topic="ai-copyright-stance-v1"'):
            self.assertIn(needle, first)
        self.assertIn("世論調査ではありません", self.s.select_one("#split").get_text())

    def test_unconfirmed_precedent_status_is_kept(self):
        # 確定した判例が無いこと（点線の表示）を冒頭に残す。決まったように見せない
        answer = self.s.select_one("#aic-answer")
        self.assertIn("確定判例は未確認", answer.get_text())
        self.assertIn("pending", answer.select_one("b.enacted")["class"])

    def test_title_description_canonical_and_structured_data_are_unchanged(self):
        # 公開ページの題名・説明は検索の計測中なので変えない。元HTML（data/page-sources）の値と同じで、構造化データもそのまま残る
        before, after = self.src, self.s
        self.assertEqual(after.title.string, before.title.string)
        for sel in ('meta[name="description"]', 'link[rel="canonical"]'):
            self.assertEqual(str(after.select_one(sel)), str(before.select_one(sel)), sel)
        self.assertEqual([str(m) for m in after.select('meta[property^="og:"], meta[name^="twitter:"]')],
                         [str(m) for m in before.select('meta[property^="og:"], meta[name^="twitter:"]')])
        self.assertEqual(after.select_one('link[rel="canonical"]')["href"], "https://sns-reaction-map.jp/ai-copyright-reaction-map.html")
        self.assertEqual(after.select('meta[name="robots"]'), [])
        lds = [sc.string.strip() for sc in after.select('script[type="application/ld+json"]')]
        self.assertEqual({json.loads(x)["@type"] for x in lds}, {"Article", "FAQPage", "BreadcrumbList"})
        self.assertIn(before.select_one('script[type="application/ld+json"]').string.strip(), lds)
        old = BeautifulSoup(self.intermediate(), "html.parser")  # 型に組み直す前のページと同じ構造化データ
        self.assertEqual(sorted(sc.string.strip() for sc in old.select('script[type="application/ld+json"]')), sorted(lds))

    def test_faq_json_ld_questions_and_answers_are_visible(self):
        faqs = [json.loads(sc.string) for sc in self.s.select('script[type="application/ld+json"]') if '"FAQPage"' in sc.string]
        self.assertTrue(faqs)
        body = re.sub(r"\s+", "", self.s.body.get_text())
        for q in faqs[0]["mainEntity"]:
            self.assertIn(re.sub(r"\s+", "", q["name"]), body, q["name"])
            self.assertIn(re.sub(r"\s+", "", q["acceptedAnswer"]["text"])[:40], body, q["name"])

    def test_counts_match_public_json(self):
        n, c = int(PUBLIC["opinion_count"]), int(PUBLIC["collected_count"])
        self.assertEqual((n, c), (4971, 7891))
        text = self.s.select_one("#split").get_text()
        self.assertIn(f"{n:,}件", text)
        self.assertIn(f"{c:,}件", text)
        for issue in PUBLIC["issues"]:
            self.assertIn(f"{int(issue['count']):,}件", self.s.find(id="issue-" + issue["id"]).get_text())

    def test_three_stances_and_seven_issues_are_shown(self):
        legend = [li.get_text() for li in self.s.select("#split ul.legend4 li")]
        self.assertEqual(legend, ["推進・活用支持", "規制・制限支持", "中立・情報"])
        self.assertEqual(len(self.s.select("#split ul.stack > li")), 8)  # 全体＋7論点
        self.assertEqual(len(self.s.select("details.issue-panel")), 7)

    def test_vote_contract_is_unchanged(self):
        old = BeautifulSoup(self.intermediate(), "html.parser")
        q1 = self.s.select_one(".fv-vote")
        self.assertEqual(q1["data-fv-topic"], "ai-copyright-stance-v1")
        old_q1 = old.select_one(".fv-vote")
        self.assertEqual([(b["data-fv-choice"], b.get("data-fv-against"), b.get_text()) for b in q1.select("button")],
                         [(b["data-fv-choice"], b.get("data-fv-against"), b.get_text()) for b in old_q1.select("button")])
        self.assertEqual(len(q1.select("button")), 3)
        # 2問目：旧ページと同じ topic・同じ要素ID・送信の計算式
        q2 = self.s.select_one("#vote-section")
        for i in ("vote-step1", "vote-step2", "vote-issue-btns", "vote-stance-btns", "vote-result", "vote-redo-btn", "share-x"):
            self.assertIsNotNone(self.s.find(id=i), i)
        self.assertIsNotNone(q2.select_one(".vote-storage-note"))  # vote-store.js が文を入れる入れ物（無いと作ろうとして失敗する）
        self.assertEqual(str(old.select_one("#vote-result")), str(self.s.select_one("#vote-result")))
        # 2問目のボタン（7論点×3立場）はスクリプトが作る。そのスクリプトが旧ページと同じであることを下で確かめる
        js_old = next(sc.string for sc in old.select("script") if sc.string and "var TOPIC='ai-copyright-issue-stance-v1'" in sc.string)
        js_new = next(sc.string for sc in self.s.select("script") if sc.string and "var TOPIC='ai-copyright-issue-stance-v1'" in sc.string)
        # 投票後のカード用の合図1行（minority_card_lib）だけが増える。送信の計算式・保存は同じ
        js_new = re.sub(r"document\.dispatchEvent\(new CustomEvent\('ai-copyright-vote:result',\{detail:\{issueIdx:issueIdx\}\}\)\);", "", js_new)
        self.assertEqual(js_old, js_new)
        self.assertIn("choiceIdx", js_new)
        for name in ("vote-config.js", "vote-store.js", "first-view.js"):
            self.assertIn(f'src="{name}', self.html)

    def test_old_anchors_still_land(self):
        ids = {e["id"] for e in self.s.select("[id]")}
        for anchor in ["issue-ai-copyright-" + k for k in ISSUES] + ["split", "vote-section", "planet-fold", "trend", "bg-timeline", "bg-classroom", "related-topics"]:
            self.assertIn(anchor, ids)
        mapping = json.loads(re.search(r"const aliases=(\{.*?\}),prefixes=", self.html, re.S).group(1))
        for old_id, new_id in mapping.items():
            self.assertIn(new_id, ids, f"{old_id} → {new_id}")
        # 旧ページ（型に組み直す前）にあって今は無い id は、行き先の読み替え表に載っている
        old_ids = {e["id"] for e in BeautifulSoup(self.intermediate(), "html.parser").select("[id]")}
        prefixes = json.loads(re.search(r"prefixes=(\[.*?\])", self.html).group(1))
        gone = sorted(i for i in old_ids - ids if i not in mapping and not any(i.startswith(p) for p in prefixes))
        self.assertEqual(gone, [])
        for old_id, new_id in {"ai-copyright-opening": "first-view", "ai-copyright-background": "system",
                               "acp-trend": "trend"}.items():
            self.assertEqual(mapping.get(old_id), new_id, old_id)

    def test_bare_issue_id_urls_shared_from_the_old_page_still_open_the_panel(self):
        # 山なみは論点を選ぶと、アドレスを #ai-copyright-learning-data の形に書き換える。そのアドレスを開いても読書面へ行く。
        # ただし読み替え表（alias）に入れてはいけない：山なみは何も指定しない通常の表示でも自分で着地してアドレスをその形にするので、
        # 入れると誰が開いても画面が論点の欄まで動いてしまう
        mapping = json.loads(re.search(r"const aliases=(\{.*?\}),prefixes=", self.html, re.S).group(1))
        for k in ISSUES:
            self.assertNotIn(f"ai-copyright-{k}", mapping)
        # 山なみより前に、アドレスを #issue-… へ書き換えておく（山なみの自動着地が画面を動かすのを避ける）
        self.assertLess(self.html.index("history.replaceState(null,'','#issue-'+h)"), self.html.index("window.PLANET_DATA="))

    def test_links_from_other_pages_resolve(self):
        ids = {e["id"] for e in self.s.select("[id]")}
        mapping = json.loads(re.search(r"const aliases=(\{.*?\}),prefixes=", self.html, re.S).group(1))
        prefixes = json.loads(re.search(r"prefixes=(\[.*?\])", self.html).group(1))
        for page in list((ROOT / "docs").rglob("*.html")):
            if page == PAGE:
                continue
            for m in re.finditer(r"ai-copyright-reaction-map\.html#([A-Za-z0-9_%.\-]+)", page.read_text(encoding="utf-8")):
                a = m.group(1)
                self.assertTrue(a in ids or a in mapping or any(a.startswith(p) for p in prefixes)
                                or a in {f"ai-copyright-{k}" for k in ISSUES}, f"{page.name} → #{a}")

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
        self.assertEqual(len(nxt.select("#related-topics .related-card")), 5)

    def test_removed_items_stay_removed_and_duplicates_are_not_shown(self):
        self.assertEqual(len(self.s.select('[id="vote-section"]')), 1)
        self.assertNotIn("topic-modern.css", self.html)
        self.assertNotIn("first-view.css", self.html)
        ids = [e["id"] for e in self.s.select("[id]")]
        self.assertEqual(len(ids), len(set(ids)))
        # 4枚の共有画像（推移の図）は型のページでは出さない。表と棒で同じ数字を示している
        self.assertEqual(self.s.select("img[src*='images/trend/ai-copyright']"), [])
        self.assertNotIn("images/trend/ai-copyright", self.html)

    def test_no_page_text_promises_a_date_that_has_passed(self):
        base = type_page.date.fromisoformat("2026-12-24") if hasattr(type_page, "date") else __import__("datetime").date(2026, 12, 24)
        for m in re.finditer(r"次の(?:更新|収集|集計)[^。]*?(\d+)月(\d+)日[^。]*。", self.s.get_text()):
            d = base.replace(month=int(m[1]), day=int(m[2]))
            self.assertGreater(d, base, m[0])

    def test_deep_link_to_issue_panel_is_not_swallowed(self):
        self.assertIn("ev.isTrusted", self.html)
        self.assertIn("scrollIntoView({block:'start',behavior:'instant'})", self.html)
        self.assertIn("history.replaceState(null,'',first)", self.html)
        self.assertLess(self.html.index("const aliases="), self.html.index("var first=location.hash"))

    def test_in_page_issue_links_remember_where_they_point(self):
        # 山なみは、論点を選ぶたびにアドレスを素の論点ID（#ai-copyright-…）へ書き換える。ページ内の #issue-… リンクは、押した行き先を覚えておいて開く
        # （素のIDを探し直す作りにすると、何も指定しない通常の表示でも画面が動くので採らない。2026-12-24 の独立レビューと実測）
        self.assertIn("clicked=a.getAttribute('href').slice(1)", self.html)
        self.assertIn("var h=clicked||decodeURIComponent(location.hash.slice(1))", self.html)
        self.assertNotIn("getElementById('issue-'+h)", self.html.split("function openHash")[1].split("}")[0])

    def test_unpublished_reason_note_names_the_issues_instead_of_a_mark_that_is_not_shown(self):
        note = next(p.get_text() for p in self.s.select("p.note") if "理由別の内訳をまだ公開していません" in p.get_text())
        self.assertIn("「利用者モラル・倫理」「法制度・規制整備」は、理由別の内訳をまだ公開していません。", note)
        self.assertNotIn("＊", self.s.main.get_text())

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
                self.assertTrue(row["id"].startswith("fr-r-" + panel["data-issue-panel"] + "-"))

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
        self.assertEqual(len(embeds), 14)  # 旧ページと同じ（7つの論点の枠に2件ずつ）
        for embed in embeds:
            self.assertIsNotNone(embed.find_parent("details", class_="original-posts"))
            self.assertIsNotNone(embed.find_parent("details", class_="issue-panel"))
        self.assertEqual(len(self.s.select("details.original-posts")), 7)
        self.assertFalse(re.findall(r'<(?:blockquote|iframe)[^>]*(?:twitter|x\.com)', self.html))
        old = BeautifulSoup(self.intermediate(), "html.parser")
        self.assertEqual(sorted(e.get("data-x-id") or e.get("data-tweet-id") or str(e) for e in self.s.select(".x-embed")),
                         sorted(e.get("data-x-id") or e.get("data-tweet-id") or str(e) for e in old.select(".x-embed")))

    def test_type_css_is_only_read_by_this_page(self):
        for page in (ROOT / "docs").glob("*.html"):
            text = page.read_text(encoding="utf-8")
            if page.name == PAGE.name:
                self.assertIn("ai-copyright-type.css", text)
                self.assertIn("site-type.css", text)
            else:
                self.assertNotIn("ai-copyright-type.css", text, page.name)

    def test_planet_markers_and_fold_stay(self):
        self.assertIn("<!-- PLANET_SECTION_START -->", self.html)
        self.assertIn("<!-- CLASSROOM_START -->", self.html)
        self.assertIn("<!-- ARTICLE_TRUST_START -->", self.html)
        self.assertEqual(len(self.s.select("#planet-fold #planet-block")), 1)
        self.assertIn("window.PLANET_DATA=", self.html)
        self.assertIn("window.AiCopyrightReading=", self.html)

    def test_neutral_presentation_of_split_bars(self):
        # 帯の文字は「その行で一番多い立場」を同じ書き方で示す。規制・推進のどちらかだけを強調する書き方にしない
        rows = self.s.select("#split ul.stack > li")
        self.assertEqual(len(rows), 8)
        for li in rows:
            ems = li.select(".sbar em")
            self.assertEqual(len(ems), 1)
            self.assertRegex(ems[0].get_text(), r"^(推進 |規制 |中立 )?\d+\.\d%$")

    def test_trend_shows_tables_instead_of_images_and_keeps_the_ai_switch_note(self):
        trend = self.s.select_one("#trend")
        self.assertEqual(len(trend.select("ul.stack.two > li")), 2)
        self.assertEqual(len(trend.select("#ai-copyright-trend-panel-stance tbody tr")), 15)
        self.assertEqual(len(trend.select("#ai-copyright-trend-panel-issue tbody tr")), 15)
        self.assertEqual(len(trend.select("#ai-copyright-trend-panel-issue caption")), 1)  # 表の見出しは1つだけ
        self.assertIn("分類に使うAIを切り替えました", trend.get_text())
        self.assertIn("世論調査ではありません", trend.get_text())

    def test_build_is_repeatable_and_matches_published_page(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            redesign.build(layout.source_for_refresh(ROOT), out / "a", "release")
            redesign.build(layout.source_for_refresh(ROOT), out / "b", "release")
            a = (out / "a" / redesign.PAGE).read_text(encoding="utf-8")
            self.assertEqual(a, (out / "b" / redesign.PAGE).read_text(encoding="utf-8"))
            self.assertEqual(a, self.html)

    @unittest.skipUnless(PRIVATE.exists(), "非公開の正典（social-samples）が無い環境（CI）では確かめられない")
    def test_rebuild_path_reproduces_the_published_page(self):
        # 新デザイン公開後に作り直す経路（ai_copyright_layout.rebuild）も、型の並びの同じページになる
        self.assertFalse(layout.rebuild(ROOT, check=True))

    def test_conclusion_stops_when_its_basis_changes(self):
        from scripts import first_view
        intermediate = self.intermediate()
        self.assertEqual(type_page.render(intermediate, ROOT, "release"), self.html)
        with mock.patch.object(first_view, "fact_mismatches", return_value=["確定判例の状況が変わりました"]):
            with self.assertRaisesRegex(ValueError, "結論の根拠"):
                type_page.render(intermediate, ROOT, "release")

    def test_preview_has_noindex_and_no_ads(self):
        with tempfile.TemporaryDirectory() as temp:
            redesign.build(layout.source_for_refresh(ROOT), Path(temp), "preview")
            page = (Path(temp) / redesign.PAGE).read_text(encoding="utf-8")
        self.assertIn('content="noindex"', page)
        self.assertNotIn("googlesyndication", page)

    def test_provenance_stops_when_a_number_on_the_page_is_changed(self):
        from scripts import ai_copyright_type_provenance as prov
        self.assertIn("#split", prov.verified_selectors(self.html, ROOT))
        first_bar = re.search(r"flex:(\d+) 1 0", self.html).group(1)
        broken = self.html.replace(f"flex:{first_bar} 1 0", f"flex:{int(first_bar) + 1} 1 0", 1)
        self.assertNotEqual(broken, self.html)
        with self.assertRaises(ValueError):
            prov.verified_selectors(broken, ROOT)

    def test_provenance_checks_table_percentages_and_trend_tables(self):
        from scripts import ai_copyright_type_provenance as prov
        for old, new in (
            ("<small>72.6%</small>", "<small>72.7%</small>"),     # 件数の表の割合
            ("25.2%<small>52件</small>", "25.2%<small>53件</small>"),  # 推移の立場の表の件数
            ("57.8%<small>119件</small>", "58.8%<small>119件</small>"),  # 推移の立場の表の割合
            ("36.0%<small>（71件）</small>", "37.0%<small>（71件）</small>"),  # 推移の論点の表の割合
        ):
            self.assertIn(old, self.html, old)
            with self.assertRaises(ValueError, msg=old):
                prov.verified_selectors(self.html.replace(old, new, 1), ROOT)

    def test_sentences_from_the_old_page_are_kept(self):
        text = self.s.get_text(" ", strip=True)
        old_text = BeautifulSoup(self.intermediate(), "html.parser").get_text(" ", strip=True)
        for sentence in (
            "Xの投稿サンプルの構成比であり、世論調査ではありません。",
            "同じ人の意見が動いたことも、世論全体の変化も示しません。",
            "2026年12月5日の回から、分類に使うAIを切り替えました。それ以前の回との差には、AIの違いも含まれます。",
        ):
            self.assertIn(sentence, old_text)
            self.assertIn(sentence, text)

    def test_vote_redo_button_is_shown_after_voting(self):
        css = (ROOT / "docs/ai-copyright-type.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"#vote-result \.vote-result-actions button\{display:inline-flex!important")


if __name__ == "__main__":
    unittest.main()
