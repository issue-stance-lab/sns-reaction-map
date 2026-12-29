import sys
import unittest
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from proportional_seat_reduction_taxonomy import ISSUES, STANCES

class TaxonomyTest(unittest.TestCase):
    def test_taxonomy_matches_planet_and_public_config(self):
        import json
        planet=yaml.safe_load((ROOT/'configs/planet/proportional-seat-reduction.yaml').read_text())
        public=json.loads((ROOT/'configs/public-data-taxonomy.json').read_text())
        self.assertEqual(set(ISSUES),{x['key'] for x in planet['issues']})
        self.assertEqual(set(STANCES),{x['key'] for x in planet['stances']})
        self.assertIn('proportional-seat-reduction', public['themes'])

if __name__=='__main__': unittest.main()
