import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_proportional_seat_page import build

class ProportionalPageTest(unittest.TestCase):
    def test_vote_config_and_privacy(self):
        rows = [{'tweet_id':'1','fetched_at':'2026-12-27T00:00:00Z','text':'非公開の本文','classification':{'relevant':True,'opinion':True,'stance':'比例削減に賛成','issue':'その他'}}]
        page = build(rows)
        self.assertIn('data-fv-topic="proportional-seat-reduction-stance-v1"', page)
        self.assertIn('id="vote-redo-btn"', page)
        self.assertIn('location.hostname!=="sns-reaction-map.jp"', page)
        self.assertIn('noindex,nofollow', page)
        self.assertNotIn('非公開の本文', page)
        self.assertEqual(page, build(rows))

if __name__ == '__main__':
    unittest.main()
