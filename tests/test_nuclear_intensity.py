import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from scripts import classify_nuclear_intensity as mod

class IntensityTest(unittest.TestCase):
    def test_warning_stops_without_fabricating_results(self):
        base=mod.ROOT/'.staging';base.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as t:
            root=Path(t); inp=root/'in.json';out=root/'out';home=root/'home';(home/'.hermes').mkdir(parents=True)
            (home/'.hermes/config.yaml').write_text('model:\n  provider: opencode-go\n  default: deepseek-v4.1-flash\n')
            inp.write_text(json.dumps([{'tweet_id':'1','text':'意見','classification':{'relevant':True,'opinion':True}}],ensure_ascii=False))
            prov={'classifier':{'script_sha256':hashlib.sha256(Path(mod.__file__).read_bytes()).hexdigest()},'input':{},'model':{}}
            with patch.object(Path,'home',return_value=home),patch.object(mod,'build_provenance',return_value=prov),patch.object(sys,'argv',['test','--input',str(inp),'--dir',str(out),'--prepare']):
                mod.main()
            warning=SimpleNamespace(stdout='',stderr='HTTP 429',returncode=1)
            with patch.object(Path,'home',return_value=home),patch.object(mod.subprocess,'run',return_value=warning),patch.object(sys,'argv',['test','--input',str(inp),'--dir',str(out)]),contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as result:mod.main()
            self.assertEqual(result.exception.code,75)
            self.assertFalse((out/'intensity-results.json').exists())

if __name__=='__main__':unittest.main()
