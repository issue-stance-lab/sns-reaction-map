"""非公開の原潜候補では投稿本文を出さず、署名を意見から分ける。"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/build_nuclear_submarine_staging.py'
spec = importlib.util.spec_from_file_location('nuclear_staging', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def row(ident, stance, opinion=True, kind=None):
    return {'tweet_id': ident, 'text': '公開してはいけない投稿本文', 'post_kind': kind,
            'classification': {'relevant': True, 'opinion': opinion, 'stance': stance, 'issue': 'その他'}}


class NuclearStagingTest(unittest.TestCase):
    def test_counts_exclude_signature_and_do_not_publish_body(self):
        rows = [row('1', '賛成'), row('2', '反対'), row('3', '中立・情報', False, '署名・定型')]
        page = module.render(rows)
        self.assertEqual(page, module.render(rows))
        self.assertIn('意見2件。署名・定型1件', page)
        self.assertIn('3件中、反対2件で約66.7％', page)
        self.assertNotIn('公開してはいけない投稿本文', page)
        self.assertIn('window.SNS_VOTE_CONFIG={}', page)

    def test_rejects_duplicate_and_signature_counted_as_opinion(self):
        with self.assertRaises(ValueError):
            module.render([row('1', '賛成'), row('1', '反対')])
        with self.assertRaises(ValueError):
            module.render([row('1', '反対', True, '署名・定型')])

    def test_cannot_write_to_public_directory(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / 'in.json'
            source.write_text(json.dumps([row('1','賛成')], ensure_ascii=False))
            result = subprocess.run([sys.executable, str(SCRIPT), '--input', str(source), '--output', str(ROOT / 'docs/nuclear-staging-forbidden-test.html')], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('公開ゲート未完了', result.stderr)
            self.assertFalse((ROOT / 'docs/nuclear-staging-forbidden-test.html').exists())

if __name__ == '__main__':
    unittest.main()
