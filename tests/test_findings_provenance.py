import json
import unittest
from pathlib import Path

from scripts.build_articles import theme_section
from scripts.findings_provenance import verified_selectors

ROOT = Path(__file__).resolve().parents[1]
THEMES = ("bike-blue-ticket", "bukatsu-chiiki", "elderly-license-revocation")


class FindingsProvenanceTest(unittest.TestCase):
    def page(self, theme):
        return (ROOT / "docs" / f"{theme}-reaction-map.html").read_text(encoding="utf-8")

    def test_published_sections_match_public_data(self):
        for theme in THEMES:
            if 'name="elderly-type"' in self.page(theme):
                continue  # 型に組み直した高齢者のページは「理由でどう変わる？」の節を載せない（調査/2026-12-17_免許返納の見本/説明.md）
            self.assertIn("#findings", verified_selectors(self.page(theme), ROOT, theme))

    def test_changed_number_is_rejected(self):
        for theme in THEMES:
            public = json.loads((ROOT / f"data/public/themes/{theme}.json").read_text(encoding="utf-8"))
            section = theme_section(ROOT / "configs" / f"{theme}-findings.md", public, "findings")
            broken = section.replace(f"{public['opinion_count']:,}件", f"{public['opinion_count'] + 1:,}件")
            with self.assertRaises(ValueError):
                verified_selectors(broken, ROOT, theme)

    def test_findings_come_after_vote(self):
        for theme in THEMES:
            page = self.page(theme)
            if 'name="elderly-type"' in page:
                continue
            self.assertLess(page.index('id="vote-section"'), page.index('id="findings"'))


if __name__ == "__main__":
    unittest.main()
