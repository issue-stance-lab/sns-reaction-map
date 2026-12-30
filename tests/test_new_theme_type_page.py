"""新3テーマ（原子力潜水艦・衆院比例定数削減・防衛費の財源）の「型」への組み直しを固定する（2026-12-30）。

入力は変更前の公開ページ（tests/fixtures/new-theme-type/<テーマ>-before.html）。生成器 scripts/new_theme_type_page.py の出力が
docs/ のページと一致すること、変えてはいけないもの（SEO・H1・投票・計測タグ・数字）が変わっていないことを確かめる。
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.new_theme_type_page import to_type_page, stance_issue_counts  # noqa: E402

THEMES = ("nuclear-submarine", "proportional-seat-reduction", "defense-funding")


def before(t):
    raw = (ROOT / f"tests/fixtures/new-theme-type/{t}-before.html").read_text(encoding="utf-8")
    from scripts.theme_page_dates import page_date
    current = page_date(ROOT, t)
    raw = re.sub(r'("dateModified": ")\d{4}-\d{2}-\d{2}("\s*)', rf'\g<1>{current}\2', raw)
    return re.sub(r'(更新日 <time datetime=")\d{4}-\d{2}-\d{2}(">)\d{4}-\d{2}-\d{2}(</time>)', rf'\g<1>{current}\g<2>{current}\g<3>', raw)


def live(t):
    return (ROOT / f"docs/{t}-reaction-map.html").read_text(encoding="utf-8")


def between(p, a, b):
    return re.sub(r"\s*/>", ">", p[p.index(a):p.index(b) + len(b)])  # <meta .../> と <meta ...> の書き方の違いは同じものとみなす


class NewThemeTypePageTests(unittest.TestCase):
    def test_docs_match_generator_and_are_stable(self):
        for t in THEMES:
            with self.subTest(t):
                out = to_type_page(before(t), t, ROOT)
                self.assertEqual(out, live(t))
                self.assertEqual(to_type_page(out, t, ROOT), out)  # 組み直し済みはそのまま返す

    def test_protected_parts_unchanged(self):
        seo = json.loads((ROOT / "configs/theme-seo.json").read_text(encoding="utf-8"))["themes"]
        for t in THEMES:
            b, a = before(t), live(t)
            with self.subTest(t):
                self.assertEqual(between(a, "<!-- SEO_META_START -->", "<!-- SEO_META_END -->"), between(b, "<!-- SEO_META_START -->", "<!-- SEO_META_END -->"))
                self.assertEqual(between(a, "<!-- ARTICLE_JSON_LD_START -->", "<!-- ARTICLE_JSON_LD_END -->"), between(b, "<!-- ARTICLE_JSON_LD_START -->", "<!-- ARTICLE_JSON_LD_END -->"))
                for marker in ("<!-- CLASSROOM_START -->", "<!-- RESEARCH_CONDITIONS_START -->", "<!-- ARTICLE_TRUST_START -->"):
                    self.assertEqual(a.count(marker), 1)
                for tag in ("G-K10S4YCZFH", "ca-pub-2542211932832864", "vote-store.js", "first-view.js", "vote-config.js"):
                    self.assertEqual(a.count(tag), b.count(tag), tag)
                # 投票: 投票ID・選択肢・やり直しの動き
                self.assertEqual(re.findall(r'data-fv-topic="([^"]+)"', a), re.findall(r'data-fv-topic="([^"]+)"', b))
                self.assertEqual(re.findall(r'data-fv-choice="(\d+)"', a), re.findall(r'data-fv-choice="(\d+)"', b))
                self.assertEqual(re.findall(r"<button[^>]*data-fv-choice[^>]*>(.*?)</button>", a), re.findall(r"<button[^>]*data-fv-choice[^>]*>(.*?)</button>", b))
                self.assertIn("window.VoteStore.clear('sns_vote_", a)
                # H1 は検索の計測中の表示見出しと文字まで同じ
                theme = next(x for x in seo if x["id"] == t)
                h1 = re.sub(r"<[^>]+>", "", re.search(r"<h1[^>]*>(.*?)</h1>", a, re.S)[1])
                self.assertEqual(h1, theme.get("display_headline", theme["headline"]))
                # 「その他」の扱い: 論点の行に残る
                self.assertIn("その他", a)
                # 外した旧部品
                self.assertNotIn("topic-modern.css", a)

    def test_numbers_match_public_data(self):
        for t in THEMES:
            with self.subTest(t):
                stances, issues = stance_issue_counts(ROOT, t)
                a = live(t)
                pub = json.loads((ROOT / f"docs/data/themes/{t}.json").read_text(encoding="utf-8"))
                self.assertEqual(sum(i["count"] for i in issues), pub["opinion_count"])
                self.assertIn(f"意見{pub['opinion_count']}件・収集{pub['collected_count']}件", a)
                for i in issues:
                    self.assertIn(f'id="issue-{i["id"]}"', a)
                    self.assertIn(f'href="#issue-{i["id"]}"', a)

    def test_rows_and_public_data_agree(self):
        for t in THEMES:
            path = ROOT / f"social-samples/{t}_hermes_arena_classified.json"
            if not path.exists():
                self.skipTest("非公開の分類データがありません")
            rows = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(stance_issue_counts(ROOT, t, rows), stance_issue_counts(ROOT, t))

    def test_order_and_few_rule(self):
        for t in THEMES:
            a = live(t)
            with self.subTest(t):
                self.assertLess(a.index('class="crumb"'), a.index("<h1>"))
                self.assertLess(a.index('id="split"'), a.index('id="vote"'))
                self.assertLess(a.index('id="vote"'), a.index('id="context"'))
                self.assertLess(a.index("<!-- CLASSROOM_START -->"), a.index("<!-- ARTICLE_TRUST_START -->"))
                self.assertLess(a.index("<!-- RESEARCH_CONDITIONS_START -->"), a.index('<section class="stats"'))
        # 件数が少ない論点は割合を出さない
        self.assertIn("割合なし", live("defense-funding"))


if __name__ == "__main__":
    unittest.main()
