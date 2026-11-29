"""Fixed v1 inputs from 62c91bbf, before the November 29 data refresh."""

from pathlib import Path
import tarfile

FIXTURE = Path(__file__).parent / "fixtures" / "bukatsu-v1-inputs.tar.gz"


def restore_v1_inputs(root):
    with tarfile.open(FIXTURE) as archive:
        archive.extractall(root, filter="data")
    return root / "data/page-sources/bukatsu-chiiki.html"
