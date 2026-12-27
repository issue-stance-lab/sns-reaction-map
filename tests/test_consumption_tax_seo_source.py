import json
import unittest
from pathlib import Path
from scripts.build_consumption_tax_page import DESCRIPTION

class ConsumptionTaxSeoSourceTest(unittest.TestCase):
    def test_generator_uses_the_configured_current_description(self):
        root=Path(__file__).resolve().parents[1]
        themes=json.loads((root/'configs/theme-seo.json').read_text(encoding='utf-8'))['themes']
        expected=next(x['description'] for x in themes if x['id']=='consumption-tax-cut')
        self.assertEqual(DESCRIPTION,expected)
        self.assertIn('法律は2026年12月14日に成立', DESCRIPTION)
        self.assertNotIn('法律成立前', DESCRIPTION)

if __name__=='__main__':unittest.main()
