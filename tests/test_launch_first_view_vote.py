import importlib.util
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('check_launch',ROOT/'.claude/skills/new-topic/scripts/check_launch.py')
launch=importlib.util.module_from_spec(spec);spec.loader.exec_module(launch)

class FirstViewLaunchTest(unittest.TestCase):
    def test_first_view_topic_and_choices_are_checked(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'docs').mkdir();(root/'supabase/functions/cast-vote').mkdir(parents=True)
            (root/'supabase/functions/cast-vote/index.ts').write_text('const TOPIC_CHOICES={"sample-stance-v1":4};')
            page=root/'docs/sample.html';old=launch.ROOT;launch.ROOT=root
            try:
                for choices,expected in [([0,1,2,3],'OK'),([0,1,2,4],'NG')]:
                    page.write_text('<div data-fv-topic="sample-stance-v1">'+''.join(f'<button data-fv-choice="{i}"></button>' for i in choices)+'</div>')
                    launch.results.clear();launch.check_vote_registration('sample','docs/sample.html')
                    self.assertIn(expected,[x[0] for x in launch.results if x[1]=='投票選択肢数'])
            finally:launch.ROOT=old;launch.results.clear()

if __name__=='__main__':unittest.main()
