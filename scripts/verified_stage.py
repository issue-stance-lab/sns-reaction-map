"""採用前後のどちらでも、変更前原本と独立確認記録を再検証する。"""
from __future__ import annotations
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
try:
    from . import refresh_completion as completion
except ImportError:
    import refresh_completion as completion


def verify(root: Path, topic: str, stage: Path):
    candidate=stage/'cumulative-candidate.json';proof=stage/'editorial-completion.json';baseline=stage/'baseline-before-adoption.json'
    if not baseline.exists():
        return completion.validate(root,topic,candidate,proof,wave_path=stage/'new-only.json')
    data=json.loads(proof.read_text(encoding='utf-8'));digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    current=completion.baseline_path(root,topic)
    if digest(baseline)!=data.get('baseline_sha256') or digest(current) not in {data.get('baseline_sha256'),data.get('candidate_sha256')}:
        raise ValueError('正式原本または更新前の原本が確認時と異なります')
    with tempfile.TemporaryDirectory(prefix='verified-stage-') as directory:
        tmp=Path(directory)
        for relative in [Path('THEMES.yaml'),Path('configs/planet')/f'{topic}.yaml']:
            destination=tmp/relative;destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/relative,destination)
        for record in data.get('records',[]):
            review=record.get('review') or {};source=Path(review.get('source_file') or '')
            if source.is_absolute() or '..' in source.parts or source.parts[:2] not in {('quality','reviews'),('data','verification')}:
                raise ValueError('確認の出所が正しくありません')
            destination=tmp/source;destination.parent.mkdir(parents=True,exist_ok=True)
            if not destination.exists():shutil.copyfile(root/source,destination)
        target=tmp/current.relative_to(root);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(baseline,target)
        return completion.validate(tmp,topic,candidate,proof,wave_path=stage/'new-only.json')
