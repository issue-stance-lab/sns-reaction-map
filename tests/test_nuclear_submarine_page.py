"""原潜ページの本文漏れ防止と本文確認ゲートを検査する。"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_nuclear_submarine_page as page


def row(ident, stance):
    return {'tweet_id': ident, 'text': '非公開本文', 'classification': {
        'relevant': True, 'opinion': True, 'stance': stance, 'issue': 'その他'}}


class NuclearPageTest(unittest.TestCase):
    def test_production_assets_and_no_post_text(self):
        result = page.build([row('1', '賛成'), row('2', '反対')])
        self.assertNotIn('非公開本文', result)
        self.assertNotIn('noindex', result)
        self.assertIn('vote-config.js', result)
        self.assertIn('location.hostname!=="sns-reaction-map.jp"', result)
        self.assertIn('id="vote-redo-btn"', result)
        self.assertIn('id="share-x"', result)
        self.assertEqual(result, page.build([row('1', '賛成'), row('2', '反対')]))

    def test_missing_body_review_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out.html'
            proc = subprocess.run([sys.executable, str(ROOT / 'scripts/build_nuclear_submarine_page.py'),
                                   '--stage', tmp, '--output', str(out)], capture_output=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(out.exists())

if __name__ == '__main__':
    unittest.main()
