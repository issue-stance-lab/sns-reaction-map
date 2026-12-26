"""部活動の地域移行ページを型（docs/site-type.css）の並びに組み直した結果（scripts/bukatsu_type_page.py）を固定する。

見本と反映の記録は 調査/2026-12-26_部活動の地域移行の見本/説明.md と 調査/2026-12-26_部活動の地域移行の反映記録.md。守ることは3つ。
1. 並び：問い→分かれ方→投票→両側の一番多い理由→制度と費用→論点ごとの理由（山なみ）→資料との照合→調査方法→次の疑問。同じ内容は1回だけ
2. 壊さないもの：題名・説明・canonical・構造化データ・投票のID（2つ）・山なみ・出典・件数・授業の節・調査条件・旧アンカー
3. 型のCSSはこのページだけが読む（他のテーマ・トップ・記事には広げない）
"""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from scripts import build_bukatsu_redesign_v2 as redesign
from scripts import bukatsu_layout as layout
from scripts import bukatsu_type_page as type_page

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "bukatsu-chiiki-reaction-map.html"
TOPIC = "bukatsu-chiiki"
PUBLIC = json.loads((ROOT / "docs/data/themes/bukatsu-chiiki.json").read_text(encoding="utf-8"))
PLANET = yaml.safe_load((ROOT / "configs/planet/bukatsu-chiiki.yaml").read_text(encoding="utf-8"))
SUB_ISSUES = PLANET["sub_issues"]
SECTIONS = ["first-view", "split", "vote", "top-reasons", "system", "bukatsu-chiiki-reading", "check", "trend", "method", "next"]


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
        self.assertEqual(len(self.s.select('meta[name="bukatsu-type"][content="type-v1"]')), 1)
        self.assertEqual(len(self.s.select('meta[name="bukatsu-layout"]')), 1)  # 更新経路（bukatsu_layout）が新デザインの印として読む
        hrefs = [x["href"] for x in self.s.select('link[rel="stylesheet"]')]
        self.assertIn("site-type.css?v=1", hrefs)
        self.assertIn("bukatsu-type.css?v=1", hrefs)
        for gone in ("topic-modern.css", "first-view.css"):
            self.assertFalse([h for h in hrefs if h.startswith(gone)], gone)  # 旧CSSを読まない
        self.assertEqual(self.s.body["class"], ["bukatsu-type"])
        self.assertTrue((ROOT / "docs/bukatsu-type.css").is_file())

    def test_type_css_is_read_only_by_this_page(self):
        for path in (ROOT / "docs").glob("*.html"):
            if path.name == PAGE.name:
                continue
            self.assertNotIn("bukatsu-type.css", path.read_text(encoding="utf-8"), path.name)

    def test_section_order(self):
        main = self.s.select_one("main")
        ids = [e["id"] for e in main.select("#first-view, #split, #vote, #top-reasons, #system, #bukatsu-chiiki-reading, #check, #trend, #method, #next")]
        self.assertEqual(ids, SECTIONS)

    def test_seo_and_structured_data_unchanged(self):
        seo = json.loads((ROOT / "configs/theme-seo.json").read_text(encoding="utf-8"))
        theme = seo["themes"][TOPIC] if isinstance(seo["themes"], dict) else next(t for t in seo["themes"] if t["id"] == TOPIC)
        self.assertEqual(self.s.title.text, theme["headline"] + "｜SNS反応まっぷ")
        self.assertEqual(self.s.h1.get_text(), theme["display_headline"])  # H1 は検索の計測中の題名と文字まで同じ
        self.assertEqual(self.s.select_one('meta[name="description"]')["content"], theme["description"])
        self.assertEqual(self.s.select_one('link[rel="canonical"]')["href"], "https://sns-reaction-map.jp/bukatsu-chiiki-reaction-map.html")
        self.assertFalse(self.s.select('meta[name="robots"]'))  # 見本だけに付けた noindex が本番に混ざらない
        kinds = {json.loads(x.string)["@type"] for x in self.s.select('script[type="application/ld+json"]')}
        self.assertTrue({"Article", "FAQPage", "BreadcrumbList"} <= kinds, kinds)
        faq = [json.loads(x.string) for x in self.s.select('script[type="application/ld+json"]') if '"FAQPage"' in x.string][0]
        visible = [T.get_text(strip=True) for T in self.s.select("#bg-faq dl.kv > div dt")]
        self.assertEqual([q["name"] for q in faq["mainEntity"]], visible)  # 画面に出す「よくある質問」と構造化データが一致
        for marker in ("SEO_META", "ARTICLE_JSON_LD", "FAQ_JSON_LD", "ADSENSE_TAG", "GA_TAG", "FIRST_VIEW_HEAD", "RESEARCH_CONDITIONS", "CLASSROOM", "PLANET_SECTION"):
            self.assertEqual(self.html.count(f"<!-- {marker}_START -->"), 1, marker)
            self.assertEqual(self.html.count(f"<!-- {marker}_END -->"), 1, marker)

    def test_split_counts_come_from_public_data(self):
        keys = type_page.KEYS  # 山なみの立場の名前（読み上げの中の名前でもある）
        names = type_page.SHORT  # 帯の読み上げ・帯の中の名前（短い名前）
        ids = {st["key"]: st["id"] for st in PLANET["stances"]}
        shown = [i for i in PUBLIC["issues"] if i["count"] > 0]  # 0件の論点は出さない
        by_id = {i["id"]: i for i in shown}
        rows = self.s.select("#split ul.stack > li")
        self.assertEqual(len(rows), 1 + len(by_id))

        def count(issue, key):
            return next((x["count"] for x in issue["stances"] if x["id"] == ids[key]), 0)

        total = [sum(count(i, k) for i in shown) for k in keys]
        self.assertEqual(sum(total), PUBLIC["opinion_count"])
        want_all = f"全体 {PUBLIC['opinion_count']}件。" + "、".join(f"{k}{c}件" for k, c in zip(names, total))
        self.assertEqual(rows[0].select_one(".sbar")["aria-label"], want_all)
        for row in rows[1:]:
            iid = row.select_one(".nm a")["href"][len("#issue-"):]
            issue = by_id[iid]
            counts = [count(issue, k) for k in keys]
            name = row.select_one(".nm a").text  # 行の名前は分類名（山なみの論点の名前）
            self.assertEqual(row.select_one(".sbar")["aria-label"], f"{name} {issue['count']}件。" + "、".join(f"{k}{c}件" for k, c in zip(names, counts)))
            self.assertEqual(len(row.select("em")), 1)  # 最も多い立場の帯に、名前か割合の文字が付く
            self.assertNotIn("少数", row.select_one(".nm small").text)  # どの論点も10件以上

    def test_every_issue_with_opinions_has_a_row(self):
        labels = {i["label"] for i in PUBLIC["issues"] if i["count"] > 0}
        self.assertEqual(labels, {a.text for a in self.s.select("#split ul.stack > li .nm a")})
        self.assertEqual(len(self.s.select("#split .legend4 li")), 4)

    def test_two_votes_keep_ids_and_machinery(self):
        v1 = self.s.select_one("#vote .fv-vote")
        self.assertEqual(v1["data-fv-topic"], "bukatsu-chiiki-stance-v1")
        self.assertEqual([b["data-fv-choice"] for b in v1.select("button[data-fv-choice]")], ["0", "1", "2", "3"])
        self.assertTrue(v1.select_one(".fv-msg"))
        v2 = self.s.select_one("details#vote-section")
        self.assertEqual(v2["data-vote-topic"], "bukatsu-chiiki-issue-stance-v1")
        for ident in ("vote-step1", "vote-step2", "vote-result"):
            self.assertTrue(v2.select_one("#" + ident), ident)
        script = next(x.string for x in self.s.select("script") if x.string and "var TOPIC='bukatsu-chiiki-issue-stance-v1'" in x.string)
        self.assertIn("choiceIdx:issueIdx*STANCES.length+stanceIdx", script)  # 集計の番号の計算を変えない
        self.assertIn("var VOTE_ISSUES=[", script)
        self.assertTrue(self.s.select_one("script[src^='first-view.js']"))
        self.assertTrue(self.s.select_one("script[src^='vote-store.js']"))
        for card in self.s.select("#top-reasons article.fv-reason"):
            self.assertIn(card["data-fv-side"], ("yes", "no"))  # 投票後に反対側へ印を付けるために first-view.js が読む

    def test_planet_is_kept_inside_one_fold(self):
        fold = self.s.select_one("details#planet-fold")
        self.assertTrue(fold.select_one("#planet-block"))
        data = re.search(r"window\.PLANET_DATA=(\{.*?\});?</script>", self.html, re.S)
        planet = json.loads(data.group(1).rstrip(";"))
        self.assertEqual(planet["totals"]["opinions"], PUBLIC["opinion_count"])
        self.assertEqual(len(self.s.select("#planet-block")), 1)
        self.assertEqual(len(self.s.select('script#planet-data')), 1)
        tail = self.html[self.html.index("</footer>"):]
        self.assertIn("window.BukatsuReading", tail)  # 山を押すと下の論点が開く
        self.assertIn("前の対話式の山なみ", tail)
        self.assertIn("history.replaceState(null,'','#issue-'+h)", self.html[: self.html.index("</head>") + 400] + self.html)

    def test_issue_panels_keep_reasons_counts_and_posts(self):
        from scripts.bukatsu_redesign_provenance import _v2_reread  # noqa: PLC0415

        table = json.loads((ROOT / "data/bukatsu-chiiki_reread-stances.json").read_text(encoding="utf-8"))["stances"]
        reading = json.loads((ROOT / "configs/bukatsu-chiiki-reading.json").read_text(encoding="utf-8"))
        reread = _v2_reread(ROOT, PLANET, table, reading.get("excluded_buckets", {}))
        for issue in [i for i in PUBLIC["issues"] if i["count"] > 0]:
            fold = self.s.select_one(f"#issue-{issue['id']}")
            self.assertEqual(fold.name, "details")
            self.assertIn("issue-panel", fold["class"])  # X埋め込みの読み込みがこの印を見る
            self.assertEqual(fold["data-issue-panel"], issue["id"])
            self.assertIn(f"{issue['count']:,}件", fold.select_one("summary small").text)
            rows = fold.select("details.rs[data-reason]")
            rr = reread.get(issue["label"])
            if rr is None:  # 理由の内訳が未公開の論点（地域格差・その他）
                self.assertFalse(rows)
                self.assertIn("理由は未公開です", fold.text)
                continue
            self.assertEqual({r["data-reason"] for r in rows}, set(rr["buckets"]))
            for r in rows:
                self.assertEqual(r.select_one("summary b").text, f"{int(rr['buckets'][r['data-reason']]['count']):,}件")
            self.assertLessEqual(sum(int(r.select_one("summary b").text.replace(",", "").replace("件", "")) for r in rows), issue["count"])
            if rr["excluded"]:  # 区分に当てはまらないとして除いた明細は、数え方の注記に件数で残す
                self.assertEqual(fold.select_one("[data-excluded]")["data-excluded"], str(len(rr["excluded"])))
            for post in fold.select("details.original-posts"):
                self.assertTrue(post.select("a.x-original-link, a[href*='x.com/']"))

    def test_reason_rows_are_readable_by_first_view(self):
        import first_view  # noqa: PLC0415

        rows = first_view.reason_rows(ROOT, TOPIC, self.html)
        self.assertTrue(rows)
        for r in rows:
            self.assertTrue(r["stances"], r)

    def test_check_section_keeps_every_claim_and_source(self):
        check = self.s.select_one("#check")
        self.assertEqual(len(check.select("[data-claim]")), len(PUBLIC["claim_verification"]["claims"]))
        self.assertEqual(len(check.select("[data-sunk]")), len(PUBLIC["ocean_layer"]["sunk_continents"]))
        self.assertEqual(len(check.select("[data-vein]")), len(PUBLIC["ocean_layer"].get("veins", [])))
        for claim in PUBLIC["claim_verification"]["claims"]:
            node = check.select_one(f'[data-claim="{claim["id"]}"]')
            self.assertIn(f"{claim['matched_post_count']}件", node.text)
            for src in claim["sources"]:
                if src.get("url"):
                    self.assertTrue(node.select_one(f'a[href="{src["url"]}"]'), (claim["id"], src["url"]))

    def test_trend_keeps_two_rounds_and_small_sample_warning(self):
        trend = self.s.select_one("#trend")
        bars = trend.select("ul.stack.two > li")
        self.assertEqual(len(bars), 2)
        self.assertIn("前回", trend.text)  # 1回分の件数が少ないので、数件の違いで動く、という現行の注記

    def test_opening_answers_and_steps_are_kept(self):
        # 「いつから／費用／何が問題」は制度と費用の節の小見出し。日程は縦の7段階（いまここの印は1つ）。論点へ進むリンクは計測の印を持つ
        system = self.s.select_one("#system")
        self.assertEqual([h.get_text() for h in system.select(":scope > h3.sub-h")][:3], ["いつから？", "費用はいくら？", "何が問題？"])
        steps = system.select("ol.steps4 > li")
        self.assertEqual(len(steps), 7)
        self.assertEqual(len(system.select("ol.steps4 li.now")), 1)
        links = system.select("a[data-opening-issue]")
        self.assertGreaterEqual(len(links), 4)
        script = self.html[self.html.index("</footer>"):]
        self.assertIn("opening_issue_click", script)  # 冒頭から論点へ進むクリックの計測

    def test_municipal_filter_keeps_working(self):
        box = self.s.select_one("#bg-municipal")
        self.assertTrue(box.select_one("input[data-muni-filter]"))
        self.assertTrue(box.select_one("[data-muni-count]"))
        self.assertEqual(len(box.select("tr[data-muni-row]")), 54)
        self.assertIn("data-muni-filter", self.html[self.html.index("</footer>"):])  # 絞り込みの動き

    def test_trend_keeps_two_rounds_and_the_moving_chart(self):
        trend = self.s.select_one("#trend")
        bars = trend.select("ul.stack.two > li")
        self.assertEqual(len(bars), 2)
        # 19回分の動くグラフ（立場・論点のタブ、変化の再生）は折りたたみの中に元のまま残す。外部の埋め込みが指す2つのタブの id も同じ
        self.assertTrue(trend.select_one("details#bukatsu-chiiki-trend-more #bukatsu-chiiki-trend"))
        self.assertTrue(trend.select_one("#bukatsu-chiiki-trend-panel-stance"))
        self.assertTrue(trend.select_one("#bukatsu-chiiki-trend-panel-issue"))
        self.assertIn("const panels", self.html)
        self.assertEqual(self.html.count("<!-- TREND_CARD_START -->"), 1)
        self.assertEqual(self.html.count("/* TREND_CARD_START */"), 1)

    def test_classroom_research_and_background(self):
        self.assertTrue(self.s.select_one("#bg-classroom div.classroom-section"))
        self.assertTrue(self.s.select_one("#bg-classroom button.classroom-print-btn"))
        self.assertTrue(self.s.select_one("#planet-block #caution, #planet-block .caution"))
        for rid in ("bg-system", "bg-status", "bg-timeline", "bg-municipal", "bg-faq", "bg-classroom", "bg-unverified", "cap-method", "related-topics", "theme-articles", "findings", "opinions", "bko-steps"):
            self.assertTrue(self.s.select_one("#" + rid), rid)

    def test_internal_anchors_and_old_anchor_targets_resolve(self):
        ids = {e["id"] for e in self.s.select("[id]")}
        for a in self.s.select('a[href^="#"]'):
            target = a["href"][1:]
            if target:
                self.assertIn(target, ids, a["href"])
        script = next(x.string for x in self.s.select("script") if x.string and "const aliases=" in x.string)
        aliases = json.loads(re.search(r"const aliases=(\{.*?\})(?:,prefixes=|;?function resolve)", script, re.S).group(1))
        for old, new in aliases.items():
            self.assertIn(new, ids, (old, new))
        for old in ("bukatsu-open", "bko-count", "bukatsu-chiiki-reading", "bukatsu-chiiki-background", "cap-trend", "cap-method", "planet-block"):
            self.assertTrue(old in ids or old in aliases, old)  # 旧ページで共有されたアドレスが迷子にならない

    def test_no_past_dated_promises(self):
        text = self.s.get_text(" ")
        self.assertNotIn("次回の更新予定", text)

    def test_related_links_point_to_indexable_pages(self):
        for a in self.s.select("#next a.related-card"):
            page = BeautifulSoup((ROOT / "docs" / a["href"]).read_text(encoding="utf-8"), "html.parser")
            self.assertFalse(page.select('meta[name="robots"][content*="noindex"]'), a["href"])

    def test_builder_reproduces_the_committed_page(self):
        source = layout.source_for_refresh(ROOT)
        with tempfile.TemporaryDirectory() as temp:
            redesign.build(source, Path(temp), "release", as_of=PUBLIC["updated_on"])
            first = (Path(temp) / redesign.PAGE).read_text(encoding="utf-8")
        self.assertEqual(first, self.html)

    def test_type_render_is_deterministic(self):
        source = layout.source_for_refresh(ROOT)
        redesign.TYPE_LAYOUT = False
        try:
            with tempfile.TemporaryDirectory() as temp:
                redesign.build(source, Path(temp), "release", as_of=PUBLIC["updated_on"])
                old = (Path(temp) / redesign.PAGE).read_text(encoding="utf-8")
        finally:
            redesign.TYPE_LAYOUT = True
        self.assertNotIn('content="type-v1"', old)
        self.assertEqual(type_page.render(old, ROOT), type_page.render(old, ROOT))


class StructureGuardTests(unittest.TestCase):
    """入力のページの形が変わったとき、古い結論を出さずに止まる。"""

    def test_stops_on_a_page_without_the_expected_parts(self):
        with self.assertRaises(ValueError):
            type_page.render("<html><head></head><body><main></main></body></html>", ROOT)


if __name__ == "__main__":
    unittest.main()
