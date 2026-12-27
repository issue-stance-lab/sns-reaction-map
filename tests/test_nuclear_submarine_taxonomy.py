import json
import unittest
from pathlib import Path
import yaml
from scripts.nuclear_submarine_taxonomy import ISSUES, STANCES

ROOT=Path(__file__).resolve().parents[1]
class NuclearTaxonomyTest(unittest.TestCase):
    def test_classifier_page_and_public_data_use_the_same_labels(self):
        planet=yaml.safe_load((ROOT/'configs/planet/nuclear-submarine.yaml').read_text())
        public=json.loads((ROOT/'configs/public-data-taxonomy.json').read_text())['themes']['nuclear-submarine']
        self.assertEqual(set(ISSUES),{x['key'] for x in planet['issues']})
        self.assertEqual(set(STANCES),{x['key'] for x in planet['stances']})
        self.assertEqual(set(ISSUES),set(public['issues']))
        self.assertEqual(set(STANCES),set(public['stances']))
        self.assertEqual([k for k,v in public['issues'].items() if v['kind']=='other'],['その他'])

if __name__=='__main__':unittest.main()
