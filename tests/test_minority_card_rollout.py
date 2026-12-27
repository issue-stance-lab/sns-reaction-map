"""型のページ共通の投票後カード（docs/minority-card.js・minority-card.css・scripts/minority_card_lib.py）を固定する。

仕様は消費税・副首都と同じ（調査/2026-12-23_少数派チェックの反映記録.md、調査/2026-12-27_副首都の少数派チェック記録.md）。守ること：
中立な言い回し（多数派・少数派の語を使わない）／カードは読むだけで投票には触れない／
母数300件未満・論点30件未満は出さない／生成器から入る（手書きの差し替えにしない）／
論点の区分はそのページ自身のもの（投票の論点の並び→公開JSONの論点ID）／1テーマずつ広げる（反映済み以外のページには載せない）。
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from scripts import minority_card_lib as MC

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "docs/minority-card.js").read_text(encoding="utf-8")
CSS = (ROOT / "docs/minority-card.css").read_text(encoding="utf-8")
SEPARATE = ("consumption-tax-cut-reaction-map.html", "fukushuto-reaction-map.html")  # 先に作った専用の版（別のJS）

# 投票画面の論点の並び（そのページの表示名）→ 公開JSONの論点ID（接頭辞を除いた部分）。lib の設定とは別に、ここにも書いて突き合わせる（二重に書く）
EXPECTED = {
    "ai-copyright": [("学習データ・無断利用", "learning-data"), ("法制度・規制整備", "legal-framework"), ("利用者モラル・倫理", "user-ethics"),
                     ("クリエイター保護・権利", "creator-rights"), ("技術競争・AI推進", "tech-promotion"),
                     ("AI生成物の権利・創作性", "generated-work-rights"), ("その他・わからない", "other")],
    "koshitsu-tenpakai": [("男系維持 vs 女系容認", "patrilineal-matrilineal"), ("旧宮家男系男子の養子制度", "former-royal-adoption"),
                          ("国会審議・成立手続き", "legislative-process"), ("女性天皇と女系天皇の違い", "female-emperor"),
                          ("愛子さま・皇族の地位", "princess-aiko"), ("その他・判断困難", "other")],
    "constitutional-amendment": [("改憲全般", "general"), ("9条・自衛隊", "article9"), ("緊急事態条項", "emergency"),
                                 ("国民投票・広告", "referendum"), ("政党・発議手続き", "procedure"), ("情報・議論の質", "deliberation")],
    "bukatsu-chiiki": [("費用・家庭負担", "hiyo"), ("受け皿・指導者", "ukezara"), ("教員の働き方", "kyoin"), ("教育的意義・機会", "kyoiku"),
                       ("地域格差", "kakusa"), ("制度・移行プロセス", "seido"), ("その他・わからない", "sonota")],
    "elderly-license-revocation": [("義務化・事故防止", "safety"), ("地方の足・移動権", "mobility-rights"), ("適性検査強化", "assessment"),
                                   ("代替交通の整備が先", "alternative-transport"), ("自主返納・支援充実", "voluntary-return"),
                                   ("その他・わからない", "other")],
    "bike-blue-ticket": [("取締り強化", "enforcement-support"), ("インフラ整備が先", "infrastructure-first"), ("車道走行への不安", "road-safety"),
                         ("免許制が必要", "license-requirement"), ("ルールが曖昧", "rule-ambiguity"), ("その他・わからない", "other")],
    "henoko-student-accident": [("政治的中立性", "neutrality"), ("安全管理・事故原因", "safety"), ("追悼と被害者の尊厳", "victim-dignity"),
                                ("平和教育の萎縮", "peace-education"), ("政治利用・基地問題", "base-politics"), ("報道・行政の伝え方", "public-response")],
}
# 論点名がずれていて、まだカードの名前を投票ボタンに揃えていないテーマ（揃えたら、そのテーマの行を消す。最後は空になる）
PENDING_LABEL_FIX = {"koshitsu-tenpakai", "elderly-license-revocation", "bike-blue-ticket", "henoko-student-accident"}
PAGE_FILES = {t: f"{t}-reaction-map.html" for t in MC.THEMES}


def vote_labels(html: str) -> list[str]:
    block = re.search(r"var VOTE_ISSUES=\[(.*?)\];", html, re.S) or re.search(r"var ISSUES=\[(.*?)\];", html, re.S)
    if block:
        return re.findall(r"\{k:'([^']+)'", block.group(1))
    block = re.search(r"const issues=\[(.*?)\];", html, re.S)
    return re.findall(r'"k": "([^"]+)"', block.group(1))


class SharedAssetsTest(unittest.TestCase):
    def test_neutral_wording(self):
        for word in ("多数派", "少数派", "珍しい", "仲間", "正しい側", "主流"):
            self.assertNotIn(word, JS)
        self.assertIn("意見の正しさや重みを表しません", JS)
        self.assertIn("世論調査ではありません", JS)

    def test_card_only_reads(self):
        for banned in ("VoteStore", "localStorage", "sendBeacon", "XMLHttpRequest", "method:", "POST", "cast-vote"):
            self.assertNotIn(banned, JS)
        self.assertEqual([a.split(",")[0] for a in re.findall(r"fetch\(([^)]*)\)", JS)], ["DATA_URL"])
        for theme in ("consumption", "fukushuto", "ai-copyright", "koshitsu"):  # テーマ固有の値をJSに埋め込まない（data- 属性で渡す）
            self.assertNotIn(theme, JS)

    def test_small_sample_guard(self):
        self.assertIn("MIN_TOTAL = 300, MIN_ISSUE = 30", JS)

    def test_css_scoped_to_type_pages(self):
        self.assertIn(".st .mc .mc-rows", CSS)
        self.assertNotIn("!important", CSS)

    def test_every_configured_theme_has_public_data_with_ids_in_order(self):
        for theme, cfg in MC.THEMES.items():
            data = json.loads((ROOT / f"docs/data/themes/{theme}.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(data["opinion_count"], 300, theme)  # 300件未満のテーマは対象外
            self.assertEqual(sum(i["count"] for i in data["issues"]), data["opinion_count"], theme)
            public = {i["id"] for i in data["issues"]}
            ids = [f"{theme}-{i}" for i in cfg["ids"]]
            self.assertEqual(len(ids), len(set(ids)), theme)
            self.assertLessEqual(set(ids), public, theme)

    def test_wire_page_is_idempotent(self):
        """生成済みのページをもう一度通しても、合図・CSS・スクリプトの読み込みが二重に増えない。"""
        for theme in MC.ROLLED_OUT:
            page = (ROOT / "docs" / PAGE_FILES[theme]).read_text(encoding="utf-8")
            self.assertEqual(MC.wire_page(page, theme), page, theme)

    def test_wire_page_is_idempotent_on_fresh_vote_script(self):
        issues = ",".join("{k:'論点%d'}" % n for n in range(7))
        raw = (f"<html><head></head><body><script>var TOPIC='x-issue-stance-v1';var VOTE_ISSUES=[{issues}];"
               "function showVote(issueIdx){selIssue=issueIdx;}VoteStore.cast({topicId:TOPIC});</script></body></html>")
        once = MC.wire_page(raw, "ai-copyright")
        self.assertEqual(MC.wire_page(once, "ai-copyright"), once)
        self.assertEqual(once.count("dispatchEvent"), 1)
        self.assertEqual(once.count("minority-card.css"), 1)

    def test_wire_page_refuses_when_vote_script_changes(self):
        with self.assertRaises(ValueError):
            MC.wire_page("<html><head></head><body><script>var x=1;</script></body></html>", "ai-copyright")


class RolledOutPageTest(unittest.TestCase):
    def test_rolled_out_pages(self):
        for theme in MC.ROLLED_OUT:
            with self.subTest(theme=theme):
                page = (ROOT / "docs" / PAGE_FILES[theme]).read_text(encoding="utf-8")
                tag = MC.script_tag(theme, MC.vote_labels(MC._find_vote_script(page, theme).group(1)))
                self.assertEqual(page.count(tag), 1)
                self.assertLess(page.index(tag), page.index("VoteStore.cast("))  # 読み込みが投票スクリプトより前（保存済みの投票の復元でも合図を受ける）
                self.assertEqual(page.count(f"'{theme}-vote:result'"), 1)
                self.assertEqual(page.count('href="minority-card.css?v=1"'), 1)
                self.assertIn("VoteStore.cast({topicId:TOPIC,", page)  # 送信の中身は変えない
                self.assertRegex(page, r"choiceIdx:\w+\*\w+\.length\+\w+")
                if theme in EXPECTED:
                    self.assertEqual(vote_labels(page), [l for l, _ in EXPECTED[theme]])
                    self.assertEqual(MC.THEMES[theme]["ids"], [i for _, i in EXPECTED[theme]])
                data = json.loads((ROOT / f"docs/data/themes/{theme}.json").read_text(encoding="utf-8"))
                kinds = {i["id"]: i["kind"] for i in data["issues"]}
                for vote_label, suffix in EXPECTED.get(theme, []):
                    self.assertEqual(kinds[f"{theme}-{suffix}"] == "other", vote_label.startswith("その他"), vote_label)

    def test_card_names_match_vote_button_names(self):
        """カードに出す論点名は、そのページの投票ボタンの名前と同じ言葉にする（「その他」だけは投稿の区分名として公開データのまま）。
        言葉がずれているテーマは LABELED に入れ、data-labels でボタンの名前を渡す。ずれが無いテーマは渡さない。"""
        self.assertLessEqual(set(MC.LABELED), set(MC.ROLLED_OUT))
        for theme in MC.ROLLED_OUT:
            if theme in PENDING_LABEL_FIX:
                self.assertNotIn(theme, MC.LABELED)
                continue
            with self.subTest(theme=theme):
                page = (ROOT / "docs" / PAGE_FILES[theme]).read_text(encoding="utf-8")
                data = json.loads((ROOT / f"docs/data/themes/{theme}.json").read_text(encoding="utf-8"))
                public = {i["id"]: i["label"] for i in data["issues"]}
                labels = vote_labels(page)
                ids = [f"{theme}-{i}" for i in MC.THEMES[theme]["ids"]]
                attr = re.search(r'data-labels="([^"]*)"', MC.script_tag(theme, labels)) if theme in MC.LABELED else None
                shown = dict(zip(ids, (attr.group(1).split("|") if attr else [""] * len(ids))))
                tag_in_page = re.search(r'<script src="minority-card\.js[^>]*>', page).group(0)
                self.assertEqual("data-labels=" in tag_in_page, theme in MC.LABELED)
                if attr:
                    self.assertIn(attr.group(0), tag_in_page)
                for issue_id, button in zip(ids, labels):
                    if button.startswith("その他"):
                        self.assertEqual(shown[issue_id], "")
                        continue
                    self.assertEqual(shown[issue_id] or public[issue_id], button, issue_id)  # 画面に出る名前 = 投票ボタンの名前

    def test_not_rolled_out_pages_do_not_load_card(self):
        for page in (ROOT / "docs").glob("*.html"):
            if page.name in SEPARATE or page.name in [PAGE_FILES[t] for t in MC.ROLLED_OUT]:
                continue
            self.assertNotIn("minority-card.js", page.read_text(encoding="utf-8"), page.name)
            self.assertNotIn("minority-card.css", page.read_text(encoding="utf-8"), page.name)


if __name__ == "__main__":
    unittest.main()
