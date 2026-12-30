"""公開ページの日付をテーマ台帳から取得する。"""
from datetime import date
from pathlib import Path
import yaml


def page_date(root: Path, theme_id: str) -> str:
    themes = yaml.safe_load((root / 'THEMES.yaml').read_text(encoding='utf-8'))['themes']
    theme = themes[theme_id]
    values = [date.fromisoformat(str(theme['updated_at']))]
    if theme.get('page_updated_at'):
        values.append(date.fromisoformat(str(theme['page_updated_at'])))
    return max(values).isoformat()
