"""Protect the revised answers and their generator inputs."""
import json
import unittest
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]

class SearchEntryAnswers(unittest.TestCase):
    def test_opening_config_answers(self):
        cases = {
            'henoko-student-accident': '2026年3月、研修旅行中の高校生らが乗った船2隻が辺野古沖で転覆しました。',
            'koshitsu-tenpakai': '改正皇室典範は2026年7月24日に公布され、主な規定は10月24日に施行されました。',
            'school-nickname-ban': 'あだ名の禁止を定めた記述は、国の法律や資料に見つかりませんでした。',
        }
        for slug, expected in cases.items():
            with self.subTest(slug=slug):
                cfg = json.loads((ROOT / 'configs' / f'{slug}-opening.json').read_text())
                self.assertTrue(cfg['lead'].startswith(expected))

    def test_generated_system_leads(self):
        cases = {
            'henoko-student-accident': '2026年3月、研修旅行中の高校生らが乗った船2隻が辺野古沖で転覆しました。',
            'koshitsu-tenpakai': '改正皇室典範は2026年7月24日に公布され、主な規定は10月24日に施行されました。',
            'rental-restoration': '賃貸の退去費用は、通常の使い方による傷みや経年変化まで借主が負担するものではありません。',
        }
        for slug, expected in cases.items():
            with self.subTest(slug=slug):
                soup = BeautifulSoup((ROOT / 'docs' / f'{slug}-reaction-map.html').read_text(), 'html.parser')
                self.assertTrue(soup.select_one('#system p.lead').get_text().startswith(expected))

    def test_rental_lead_is_configured(self):
        cfg = json.loads((ROOT / 'configs/rental-restoration-content.json').read_text())
        soup = BeautifulSoup((ROOT / 'docs/rental-restoration-reaction-map.html').read_text(), 'html.parser')
        self.assertEqual(soup.select_one('#system p.lead').get_text(), cfg['lead'])

if __name__ == '__main__':
    unittest.main()
