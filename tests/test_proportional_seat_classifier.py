import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import classify_proportional_seat_arena as classifier
from scripts.refresh_topic import classifier_schema

class ProportionalClassifierTest(unittest.TestCase):
    def test_schema_import_never_runs_model(self):
        issues,stances=classifier_schema(ROOT/'scripts/classify_proportional_seat_arena.py')
        self.assertEqual(issues,set(classifier.ISSUES))
        self.assertEqual(stances,set(classifier.STANCES))
    def test_model_output_is_normalized(self):
        value=[{'id':0,'relevant':True,'opinion':True,'issue':'その他','stance':'比例削減に賛成','summary':'意見','confidence':0.9,'intensity':'medium'}]
        run=lambda *args,**kw:SimpleNamespace(stdout=json.dumps(value),stderr='',returncode=0)
        row=classifier.classify_batch([{'tweet_id':'1','text':'本文'}],runner=run)[0]
        self.assertEqual(row['classification']['main_issue'],'その他')
        self.assertEqual(row['model'],'deepseek-v4.1-flash')
    def test_quota_warning_stops_before_any_result(self):
        run=lambda *args,**kw:SimpleNamespace(stdout='',stderr='HTTP 429',returncode=1)
        with self.assertRaises(RuntimeError):classifier.classify_batch([{'text':'本文'}],runner=run)

if __name__=='__main__': unittest.main()
