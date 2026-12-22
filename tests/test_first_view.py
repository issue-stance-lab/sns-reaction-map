"""最初の1画面（scripts/first_view.py・configs/first-view.json）の検査。公開ファイルだけで回る。"""
import json
import re
import sys
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import first_view  # noqa: E402

CONFIG = first_view.load(ROOT)
THEMES = CONFIG["themes"]


def page(theme: str) -> str:
    return (ROOT / "docs" / first_view.page_path(theme)).read_text(encoding="utf-8")


class FirstViewTests(unittest.TestCase):
    def test_figure_facts_are_still_current(self):
        for theme, entry in THEMES.items():
            self.assertEqual(first_view.fact_mismatches(ROOT, entry), [], theme)

    def test_published_pages_match_public_data(self):
        # データ更新で割合・理由の件数・一番多い理由が変わると、生成が止まるか差分が出る
        for theme in THEMES:
            html = page(theme)
            self.assertEqual(first_view.apply(html, theme, ROOT), html, theme)

    def test_top_page_shares_the_featured_theme(self):
        top = CONFIG["top_theme"]
        index = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        self.assertIn(first_view.render(ROOT, top, page(top), top=True), index)

    def test_assets_are_copied(self):
        for name in ("first-view.css", "first-view.js"):
            self.assertEqual((ROOT / "docs" / name).read_bytes(), (ROOT / first_view.ASSETS / name).read_bytes())

    def test_order_and_wording(self):
        order = [".fv-q", "div.fv-ratio", ".fv-vote", ".fv-reasons"]
        for theme in THEMES:
            if any(m in page(theme) for m in first_view.TYPE_MARKERS):
                continue  # 型の並びに組み直したページは tests/test_elderly_type_page.py・tests/test_consumption_tax_type_page.py で見る
            fv = BeautifulSoup(page(theme), "html.parser").select_one("#first-view")
            html = str(fv)
            positions = [html.index(str(fv.select_one(sel))) for sel in order]
            self.assertEqual(positions, sorted(positions), theme)
            self.assertNotIn("一番強い", html, theme)
            self.assertEqual(len(fv.select(".fv-reason")), 2, theme)

    def test_vote_is_counted_separately_and_matches_server(self):
        server = (ROOT / "supabase/functions/cast-vote/index.ts").read_text(encoding="utf-8")
        for theme, entry in THEMES.items():
            topic = f"{theme}-stance-v1"
            match = re.search(rf'"{topic}": (\d+),', server)
            self.assertIsNotNone(match, topic)
            self.assertEqual(int(match[1]), len(entry["vote"]), topic)
            self.assertIn(f'data-fv-topic="{topic}"', page(theme))

    def test_buttons_are_numbered_and_scripts_are_loaded(self):
        # 保存先の番号（0から）とボタンの数が、関数の許可リストの選択肢数と一致する（上の検査）。送信に要る部品も読み込む
        for theme, entry in THEMES.items():
            html = page(theme)
            numbers = re.findall(r'data-fv-choice="(\d+)"', html)
            self.assertEqual(numbers, [str(i) for i in range(len(entry["vote"]))], theme)
            for name in ("vote-config.js", "vote-store.js", "first-view.js"):
                self.assertIn(f'src="{name}', html, (theme, name))
        index = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        self.assertIn('data-fv-topic="consumption-tax-cut-stance-v1"', index)

    def test_recent_list_is_generated(self):
        rows = json.loads((ROOT / "docs/first-view-recent.json").read_text(encoding="utf-8"))
        self.assertTrue(rows)
        for row in rows:
            self.assertTrue((ROOT / "docs" / row["href"]).is_file())


if __name__ == "__main__":
    unittest.main()
