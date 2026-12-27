import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_defense_funding_page import build

class DefenseFundingPageTest(unittest.TestCase):
    def test_counts_excluded_categories_and_vote(self):
        def row(ident, stance, opinion=True, kind=None):
            return {'tweet_id':ident,'fetched_at':'2026-12-27T00:00:00Z','text':'非公開の本文','post_kind':kind,'classification':{'relevant':True,'opinion':opinion,'stance':stance,'issue':'その他'}}
        rows = [row('1','増額不要'),row('2','条件付き・情報'),row('3','条件付き・情報',False,'定型'),row('4','条件付き・情報',False,'重複'),row('5','条件付き・情報',False,'情報・報道')]
        page = build(rows)
        self.assertEqual(page, build(rows))
        self.assertIn('情報・報道1件、定型1件、重複1件', page)
        self.assertIn('data-fv-topic="defense-funding-stance-v1"', page)
        self.assertIn('id="vote-redo-btn"', page)
        self.assertIn('noindex,nofollow', page)
        self.assertNotIn('非公開の本文', page)
        with self.assertRaises(ValueError):
            build([row('1','増額不要'),row('1','増額不要')])

if __name__ == '__main__':
    unittest.main()
