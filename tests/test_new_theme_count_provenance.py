import unittest
from pathlib import Path
from scripts.new_theme_count_provenance import verified_selectors

ROOT = Path(__file__).resolve().parents[1]
TOPICS = ('nuclear-submarine', 'proportional-seat-reduction', 'defense-funding')


class NewThemeCountProvenanceTest(unittest.TestCase):
    def test_valid_distributions_and_tampered_counts(self):
        for topic in TOPICS:
            with self.subTest(topic=topic):
                source = (ROOT / 'docs' / f'{topic}-reaction-map.html').read_text(encoding='utf-8')
                self.assertEqual(set(verified_selectors(source, ROOT)), {'stack', 'issues'})
                # Alter an actual bar count, rather than just surrounding text.
                import re
                corrupted = re.sub(r'(aria-label="全体 )\d+件', r'\g<1>999件', source, count=1)
                with self.assertRaises(ValueError):
                    verified_selectors(corrupted, ROOT)
