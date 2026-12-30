import json
import tempfile
import unittest
from pathlib import Path
from scripts.new_theme_claims import render

ROOT = Path(__file__).resolve().parents[1]


class NewThemeClaimsTest(unittest.TestCase):
    def test_claims_keep_sources_and_refuse_changed_review_status(self):
        for topic in ('nuclear-submarine', 'proportional-seat-reduction', 'defense-funding'):
            with self.subTest(topic=topic), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for relative in (f'docs/data/themes/{topic}.json', f'data/verification/{topic}-claim-review.json'):
                    target = root / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes((ROOT / relative).read_bytes())
                html = render(root, topic)
                self.assertIn('AIによる照合で、人の確認は未了', html)
                claims = json.loads((root / f'docs/data/themes/{topic}.json').read_text())['claim_verification']['claims']
                self.assertEqual(html.count('data-claim='), len(claims))
                receipt = root / f'data/verification/{topic}-claim-review.json'
                value = json.loads(receipt.read_text())
                value['human_review'] = 'done'
                receipt.write_text(json.dumps(value))
                with self.assertRaises(ValueError):
                    render(root, topic)
