"""衆院比例定数の検査用ページで本文と署名を意見に混ぜない。"""
import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_proportional_seat_staging import render


def row(ident, stance, opinion=True, kind=None):
    return {'tweet_id': ident, 'text': '非公開の投稿本文', 'post_kind': kind,
            'classification': {'relevant': True, 'opinion': opinion, 'stance': stance, 'issue': 'その他'}}

class ProportionalStagingTest(unittest.TestCase):
    def test_counts_excluded_categories_and_zero_neutral(self):
        rows = [row('1', '比例削減に賛成'), row('2', '比例削減に反対'),
                row('3', '中立・情報', False, '定型'), row('4', '中立・情報', False, '重複')]
        page = render(rows)
        self.assertEqual(page, render(rows))
        self.assertIn('重複1件と定型1件', page)
        self.assertIn('中立・情報 <b>約0.0%', page)
        self.assertNotIn('非公開の投稿本文', page)
        self.assertIn('noindex,nofollow', page)
    def test_duplicate_ids_rejected(self):
        with self.assertRaises(ValueError):
            render([row('1', '比例削減に賛成'), row('1', '比例削減に反対')])

if __name__ == '__main__':
    unittest.main()
