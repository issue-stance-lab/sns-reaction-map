"""Protect the revised answers and their generator inputs."""
import json
import unittest
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]

class SearchEntryAnswers(unittest.TestCase):
    def test_opening_config_answers(self):
        cases = {
            'henoko-student-accident': '辺野古沖で研修旅行中の高校生らを乗せた船が転覆しました。',
            'koshitsu-tenpakai': '改正皇室典範では、女性皇族は結婚後も皇族の身分を保ちます。',
            'school-nickname-ban': 'あだ名の禁止を定めた記述は、国の法律や資料に見つかりませんでした。',
        }
        for slug, expected in cases.items():
            with self.subTest(slug=slug):
                cfg = json.loads((ROOT / 'configs' / f'{slug}-opening.json').read_text())
                self.assertTrue(cfg['lead'].startswith(expected))

    def test_generated_system_leads(self):
        cases = {
            'henoko-student-accident': '辺野古沖で研修旅行中の高校生らを乗せた船が転覆しました。',
            'koshitsu-tenpakai': '改正皇室典範では、女性皇族は結婚後も皇族の身分を保ちます。',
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

class MetadataPropagation(unittest.TestCase):
    def test_search_metadata_updates_without_changing_h1_or_canonical(self):
        import tempfile
        from scripts.search_entry_metadata import apply
        for slug in ('school-nickname-ban', 'constitutional-amendment'):
            with self.subTest(slug=slug), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / 'configs').mkdir()
                cfg = json.loads((ROOT / 'configs/theme-seo.json').read_text())
                theme = next(t for t in cfg['themes'] if t['id'] == slug)
                theme['headline'] = '検索の新しい題名？'
                theme['description'] = '検索の新しい説明です。'
                (root / 'configs/theme-seo.json').write_text(json.dumps(cfg, ensure_ascii=False))
                before = (ROOT / 'docs' / f'{slug}-reaction-map.html').read_text()
                after = apply(before, root, slug)
                old = BeautifulSoup(before, 'html.parser')
                new = BeautifulSoup(after, 'html.parser')
                self.assertEqual(new.title.get_text(), '検索の新しい題名？｜SNS反応まっぷ')
                self.assertEqual(new.select_one('meta[name=description]')['content'], theme['description'])
                self.assertEqual(new.select_one('meta[property="og:title"]')['content'], theme['headline'])
                self.assertEqual(new.select_one('meta[name="twitter:description"]')['content'], theme['description'])
                self.assertEqual(old.select_one('h1').get_text(), new.select_one('h1').get_text())
                self.assertEqual(old.select_one('link[rel=canonical]')['href'], new.select_one('link[rel=canonical]')['href'])
                blocks = [json.loads(tag.string) for tag in new.select('script[type="application/ld+json"]')]
                article = next(b for b in blocks if b.get('@type') == 'Article')
                self.assertEqual(article['headline'], theme['headline'])
                self.assertEqual(article['description'], theme['description'])

    def test_output_answers_are_backed_by_opening_config(self):
        for slug, key, selector in (
            ('school-nickname-ban', 'lead', '#nop-answer'),
            ('constitutional-amendment', 'short_answer', '#first-view .answer'),
        ):
            with self.subTest(slug=slug):
                cfg = json.loads((ROOT / 'configs' / f'{slug}-opening.json').read_text())
                answer = cfg[key] if isinstance(cfg[key], str) else cfg[key][0]
                first = answer.split('。')[0] + '。'
                soup = BeautifulSoup((ROOT / 'docs' / f'{slug}-reaction-map.html').read_text(), 'html.parser')
                self.assertIn(first, soup.select_one(selector).get_text())

class IndexedEntryCoverage(unittest.TestCase):
    def test_sixteen_target_pages_have_unique_indexable_search_entries(self):
        paths = [
            'constitutional-amendment-reaction-map.html', 'consumption-tax-cut-reaction-map.html',
            'bukatsu-chiiki-reaction-map.html', 'articles/bukatsu-chiiki-cities.html',
            'articles/bukatsu-chiiki-cost.html', 'articles/bukatsu-chiiki-problems.html',
            'articles/kobe-katsu.html', 'bike-blue-ticket-reaction-map.html',
            'articles/bike-blue-ticket-unfair.html', 'articles/elderly-license-refuse.html',
            'fukushuto-reaction-map.html', 'henoko-student-accident-reaction-map.html',
            'school-nickname-ban-reaction-map.html', 'ai-copyright-reaction-map.html',
            'about.html', 'articles/index.html',
        ]
        from xml.etree import ElementTree
        sitemap = ElementTree.parse(ROOT / 'docs/sitemap.xml')
        urls = {e.text for e in sitemap.findall('.//{*}loc')}
        titles, descriptions = set(), set()
        for path in paths:
            with self.subTest(path=path):
                soup = BeautifulSoup((ROOT / 'docs' / path).read_text(), 'html.parser')
                canonical = soup.select_one('link[rel=canonical]')['href']
                self.assertEqual(canonical, 'https://sns-reaction-map.jp/' + path)
                self.assertIn(canonical, urls)
                self.assertFalse(any('noindex' in x.get('content', '').lower() for x in soup.select('meta[name=robots]')))
                title = soup.title.get_text(strip=True)
                description = soup.select_one('meta[name=description]')['content']
                self.assertNotIn(title, titles)
                self.assertNotIn(description, descriptions)
                self.assertTrue(description)
                if path not in ('about.html', 'articles/index.html'):
                    self.assertIn('？', title)
                titles.add(title)
                descriptions.add(description)

    def test_builders_reproduce_changed_answers_and_metadata(self):
        import shutil
        import tempfile
        from scripts import build_nickname_redesign, build_constitutional_redesign
        from scripts.nickname_layout import source_for_refresh as nickname_source
        from scripts.constitutional_layout import source_for_refresh as constitutional_source
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            root.mkdir()
            for entry in ROOT.iterdir():
                if entry.name == 'configs':
                    shutil.copytree(entry, root / entry.name)
                else:
                    (root / entry.name).symlink_to(entry, target_is_directory=entry.is_dir())
            seo_path = root / 'configs/theme-seo.json'
            seo = json.loads(seo_path.read_text())
            for slug in ('school-nickname-ban', 'constitutional-amendment'):
                theme = next(x for x in seo['themes'] if x['id'] == slug)
                theme['headline'] = '設定から変えた題名？'
                theme['description'] = '設定から変えた説明です。'
            seo_path.write_text(json.dumps(seo, ensure_ascii=False))
            for slug, key, val, builder, source in (
                ('school-nickname-ban', 'lead', '設定を変えたあだ名の答えです。', build_nickname_redesign, nickname_source),
                ('constitutional-amendment', 'short_answer', '憲法改正は、国会が衆参それぞれ総議員の3分の2以上の賛成で発議します。', build_constitutional_redesign, constitutional_source),
            ):
                cfg_path = root / 'configs' / f'{slug}-opening.json'
                cfg = json.loads(cfg_path.read_text())
                if key == 'lead':
                    cfg[key] = val
                else:
                    cfg[key][0] = val
                cfg_path.write_text(json.dumps(cfg, ensure_ascii=False))
                out = Path(tmp) / slug
                builder.build(source(ROOT), out, mode='release', root=root)
                soup = BeautifulSoup((out / f'{slug}-reaction-map.html').read_text(), 'html.parser')
                self.assertEqual(soup.title.get_text(), '設定から変えた題名？｜SNS反応まっぷ')
                self.assertEqual(soup.select_one('meta[name=description]')['content'], '設定から変えた説明です。')
                self.assertIn(val, soup.select_one('#first-view .answer').get_text())

if __name__ == '__main__':
    unittest.main()
