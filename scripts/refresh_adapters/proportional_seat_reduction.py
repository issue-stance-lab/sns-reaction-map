"""確認済み投稿からページ候補を更新する。"""
from scripts.refresh_adapters.additional import build as build_additional, finalize as finalize_additional

def build(root, stage, current_date):
    return build_additional(root, stage, current_date, 'proportional-seat-reduction')


def finalize(root, current_date):
    return finalize_additional(root, current_date, "proportional-seat-reduction")
