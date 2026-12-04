"""公開ページ同士で言い回しが使い回されていないことを、テストからも押さえる。

`scripts/verify_page_originality.py` が exit 0 であることを確かめる。
発注書に「見出しをコピーするな」と書いても守られなかった（2026-08-18）ので、
ここで止める。
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "verify_page_originality.py"


class PageOriginalityTest(unittest.TestCase):
    def test_opening_paragraph_immediately_after_heading_is_checked(self) -> None:
        from scripts.verify_page_originality import visible_parts

        opening = "制度の要点を先に確かめてから、SNSの意見を論点ごとに読みます。"
        with tempfile.TemporaryDirectory() as directory:
            page = Path(directory) / "theme.html"
            page.write_text(f"<h1>自転車の青切符</h1><p>{opening}</p>", encoding="utf-8")
            _, leads, _ = visible_parts(page, [])
        self.assertEqual(leads, [opening])

    def test_no_recycled_wording(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], cwd=ROOT, capture_output=True, text=True
        )
        self.assertEqual(
            result.returncode,
            0,
            f"ページ間で言い回しが使い回されています:\n{result.stdout}\n{result.stderr}",
        )
