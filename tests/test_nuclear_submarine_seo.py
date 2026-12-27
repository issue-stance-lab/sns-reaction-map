import unittest
from scripts.nuclear_submarine_seo import apply

class NuclearSEOTest(unittest.TestCase):
    def test_date_required_and_entities_consistent(self):
        page='<head><meta name="description" content="old"><title>old</title></head><main></main>'
        theme={'headline':'原潜の保有','display_headline':'原潜を保有する？','description':'説明','url':'nuclear.html','image':'ogp/default.png','datePublished':'2026-12-28','dateModified':'2026-12-28'}
        site={'site_url':'https://example.jp/','organization':{'name':'編集部','url':'about.html'}}
        out=apply(page,theme,site)
        self.assertIn('"datePublished": "2026-12-28"',out)
        self.assertIn('<time datetime="2026-12-28">',out)
        self.assertIn('https://example.jp/nuclear.html',out)
        theme['datePublished']=None
        with self.assertRaises(ValueError):apply(page,theme,site)

if __name__=='__main__':unittest.main()
