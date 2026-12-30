import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.refresh_adapters import nuclear_submarine as adapter
from scripts.build_nuclear_submarine_page import build

ROOT = Path(__file__).resolve().parents[1]
class NuclearAdapterTest(unittest.TestCase):
    def test_vote_changes_are_rejected(self):
        with self.assertRaises(ValueError):adapter.vote_fingerprint('<div data-fv-topic="nuclear-submarine-stance-v1"><button data-fv-choice="0"></button></div>')
    def test_finalize_checks_public_totals_before_sync(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            public=root/'data/public/themes/nuclear-submarine.json';public.parent.mkdir(parents=True)
            canonical=root/'social-samples/nuclear-submarine_hermes_arena_classified.json';canonical.parent.mkdir()
            row={'classification':{'is_relevant':True,'is_opinion':True,'stance':'賛成'}}
            canonical.write_text(json.dumps([row],ensure_ascii=False),encoding='utf-8')
            data={'collected_count':1,'opinion_count':1,'issues':[{'stances':[{'label':'賛成','count':1}]}]}
            public.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
            with patch.object(adapter.subprocess,'run') as sync:
                adapter.finalize(root,'2026-12-28');self.assertEqual(sync.call_count,1)
                data['opinion_count']=2;public.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
                with self.assertRaises(ValueError):adapter.finalize(root,'2026-12-28')
                self.assertEqual(sync.call_count,1)

    def test_candidate_requires_verification_and_preserves_vote(self):
        rows=[{'tweet_id':'1','text':'private','fetched_at':'2026-12-27T00:00:00Z','classification':{'relevant':True,'opinion':True,'is_opinion':True,'stance':'賛成','issue':'その他'}}]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);stage=root/'stage';stage.mkdir();(root/'docs').mkdir();(root/'configs').mkdir()
            for name in ['nuclear-submarine-reaction-map.json','public-data-taxonomy.json','classroom/nuclear-submarine.json']:
                dest=root/'configs'/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes((ROOT/'configs'/name).read_bytes())
            seo={'site_url':'https://example.jp/','organization':{'name':'編集部','url':'about.html'},'themes':[{'id':'nuclear-submarine','headline':'原潜の保有','display_headline':'原子力潜水艦を保有する？','description':'説明','url':'nuclear.html','image':'ogp/default.png','datePublished':'2026-12-28','dateModified':'2026-12-28'}]}
            (root/'configs/theme-seo.json').write_text(json.dumps(seo,ensure_ascii=False),encoding='utf-8')
            (root/adapter.PAGE).write_text(build(rows),encoding='utf-8');(stage/'cumulative-candidate.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8')
            with patch.object(adapter.refresh_completion,'validate') as validate, patch('scripts.new_theme_type_page.to_type_page', side_effect=lambda page, *args: page):
                result=adapter.build(root,stage,'2026-12-28')
                validate.assert_called_once()
            self.assertIn(adapter.PAGE,result)
            self.assertEqual(json.loads(result[Path('configs/nuclear-submarine-reaction-map.json')].read_text())['issue_counts']['denominator_exceptions']['map']['difference'],1)

if __name__=='__main__':unittest.main()
