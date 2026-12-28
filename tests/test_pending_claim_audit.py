import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import public_registry_common as registry
from scripts.import_independent_claim_audit import prepare

class PendingClaimAuditTest(unittest.TestCase):
    def test_absent_is_not_started_and_incomplete_result_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(registry,'ROOT',Path(tmp)):
            self.assertEqual(registry.build_claim_verification('nuclear-submarine')['status'],'not_started')
            p=Path(tmp)/'quality/reviews/nuclear-submarine-claims-20261228.json';p.parent.mkdir(parents=True);p.write_text('{}')
            with self.assertRaises(registry.RegistryError):registry.build_claim_verification('nuclear-submarine')
    def test_import_preserves_independent_result_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); topic='nuclear-submarine';private=root/'private';private.mkdir()
            def write(path,data):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,ensure_ascii=False))
            row={'tweet_id':'1234567890123456789','text':'本文','classification':{'is_relevant':True,'is_opinion':True}}
            write(root/f'social-samples/{topic}_hermes_arena_classified.json',[row])
            tax={'themes':{topic:{'issues':{'安全':{'id':'nuclear-submarine-safety','kind':'named'}}}}};write(root/'configs/public-data-taxonomy.json',tax)
            claim={'id':'one','claim':'事実の主張','finding':'資料を確認','issue_ids':['nuclear-submarine-safety'],'matched_post_count':1,'sources':[{'name':'資料','url':'https://example.org/'}],'verdict':'fact'}
            public={'checked_on':'2026-12-28','reviewer_type':'ai_assisted','status':'complete','claims':[claim]}
            private_claim={**claim,'matched_post_ids':[row['tweet_id']]}
            write(private/'公開JSON用_claim_verification.json',public);write(private/'主張照合記録.json',{'theme':topic,'checked_on':'2026-12-28','claims':[private_claim]})
            self.assertEqual(prepare(topic,private,root),1)
            proof=root/f'quality/reviews/{topic}-claims-20261228.json'
            self.assertNotIn(row['tweet_id'],proof.read_text())
            with patch.object(registry,'ROOT',root), patch.object(registry,'TAXONOMY_PATH',root/'configs/public-data-taxonomy.json'):
                result=registry.build_claim_verification(topic);self.assertEqual(result['reviewer_type'],'ai_assisted');self.assertEqual(result['claims'],[claim])
                proof.write_text(proof.read_text()+' ')
                with self.assertRaises(registry.RegistryError):registry.build_claim_verification(topic)

if __name__=='__main__':unittest.main()
