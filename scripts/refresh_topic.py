#!/usr/bin/env python3
"""全テーマ共通の収集・分類ランナー。公開処理だけをテーマ別adapterへ委譲する。

公開できないテーマも、収集回を履歴へ保存してバックアップするところまでは同じ経路を通る。
`--promote` / `--apply-promotion` を付けない限り、累積正典・公開ページ・updated_at は変更しない。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit, urlunsplit

import yaml

try:
    from .classifier_pin import enforce_pin
    from .refresh_completion import prepare_targets as completion_targets, validate_application
    from .sync_portal_stats import parse_themes_yaml
    from .verification_data import write_verification_file
except ImportError:
    from classifier_pin import enforce_pin  # type: ignore[no-redef]
    from refresh_completion import prepare_targets as completion_targets, validate_application
    from sync_portal_stats import parse_themes_yaml  # type: ignore[no-redef]
    from verification_data import write_verification_file  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
THEMES = ROOT / "THEMES.yaml"
PIPELINES = ROOT / "configs" / "refresh-pipeline.yaml"
SEO_CONFIG = ROOT / "configs" / "theme-seo.json"
SITE_URL = "https://sns-reaction-map.jp/"


def read_rows(path: Path) -> list[dict[str, Any]]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"JSON配列が必要です: {path}")
    return rows


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def identity(row: dict[str, Any]) -> str:
    tweet_id = str(row.get("tweet_id") or "").strip()
    if tweet_id:
        return f"tweet:{tweet_id}"
    url = str(row.get("url") or "").strip()
    if url:
        parts = urlsplit(url)
        status = re.search(r"/status/(\d+)", parts.path)
        if status:
            return f"tweet:{status.group(1)}"
        canonical = urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), "", ""))
        return f"url:{canonical}"
    text = re.sub(r"\s+", " ", str(row.get("text") or "")).strip()
    if not text:
        raise ValueError("tweet_id、URL、本文のいずれもないレコードです")
    return "text:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def unique(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for row in rows:
        key = identity(row)
        if key not in seen:
            seen.add(key)
            result.append(row)
    return result


def run(command: list[str], *, label: str, root: Path = ROOT) -> None:
    print(f"[{label}] {' '.join(command)}", flush=True)
    subprocess.run(command, cwd=root, check=True)


def load_pipeline_config(path: Path = PIPELINES) -> dict[str, dict[str, str]]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    topics = value.get("topics") if isinstance(value, dict) else None
    if not isinstance(topics, dict):
        raise ValueError(f"topics設定がありません: {path}")
    return topics


def load_queries(path: Path) -> list[str]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    queries = value.get("fetch_queries") if isinstance(value, dict) else None
    if not isinstance(queries, list) or not queries:
        raise ValueError(f"fetch_queriesがありません: {path}")
    return [str(query) for query in queries]


def fetch(root: Path, queries: list[str], output: Path, wait_ms: str) -> None:
    command = [
        "node",
        str(root / "scripts" / "fetch_yahoo_realtime_node.mjs"),
        "--output",
        str(output),
        "--markdown",
        str(output.with_suffix(".md")),
        "--dedupe",
        "--wait-ms",
        wait_ms,
    ]
    for query in queries:
        command.extend(("--query", query))
    run(command, label=f"fetch {len(queries)} queries", root=root)


def classification(row: dict[str, Any]) -> dict[str, Any]:
    value = row.get("classification")
    return value if isinstance(value, dict) else {}


def classifier_schema(classifier: Path) -> tuple[set[str], set[str]]:
    script_dir = str(classifier.parent)
    inserted = script_dir not in sys.path
    if inserted:
        sys.path.insert(0, script_dir)
    try:
        values = runpy.run_path(str(classifier), run_name=f"refresh_schema_{classifier.stem}")
    finally:
        if inserted:
            sys.path.remove(script_dir)
    issues = values.get("ISSUES")
    stances = values.get("STANCES")
    if not isinstance(issues, (set, list, tuple)) or not isinstance(stances, (set, list, tuple)):
        raise ValueError(f"classifierにISSUES/STANCESがありません: {classifier}")
    return set(issues), set(stances)


def load_adapter(name: str):
    """テーマ別adapterを読み込む。

    `python3 scripts/refresh_topic.py` で起動すると sys.path[0] は scripts/ になり、
    `scripts.refresh_adapters.X` を解決できない（2026-08-07 の takaichi 公開でここに当たった）。
    リポジトリのルートを明示的に通してから読み込む。
    """
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    return importlib.import_module(f"scripts.refresh_adapters.{name}")


def taxonomy_continuity(current: list[dict[str, Any]], classifier: Path) -> dict[str, Any]:
    """累積正典の既存ラベルが、分類器の宣言する taxonomy に収まっているかを見る。

    許可ラベル検査（validate_classified）は「新規分が分類器の宣言どおりか」しか見ない。
    分類器の taxonomy を作り直したのに正典を再分類していないテーマでは、累積した瞬間に
    同義ラベルが二重に並ぶ（2026-08-03 の ai-copyright で判明: 正典は「学習データ・無断利用」、
    分類器は「学習データ無断利用」）。公開すると論点カードの件数が分裂するため、
    収集前に止める。
    """
    issues, stances = classifier_schema(classifier)
    current_issues = {
        value.get("main_issue")
        for value in (classification(row) or row for row in current)
        if isinstance(value, dict) and value.get("main_issue")
    }
    current_stances = {
        value.get("stance")
        for value in (classification(row) or row for row in current)
        if isinstance(value, dict) and value.get("stance")
    }
    return {
        "compatible": bool(current_issues) and current_issues <= issues and current_stances <= stances,
        "canonical_without_main_issue": not current_issues,
        "unknown_issues": sorted(current_issues - issues),
        "unknown_stances": sorted(current_stances - stances),
    }


# ---------------------------------------------------------------------------
# 回ごとの出所（provenance）
#
# 投稿ごとには「いつ・どの検索語で・どこから」が残っていたが、回の単位には残って
# いなかった。2026-09-06、~/.hermes/config.yaml の model.default が誰にも気づかれず
# 別モデルへ替わっていたことが分かった。どの回をどのモデルで分類したかが記録に無い
# ため、後から突き合わせる方法が無い。ここで回ごとに次の4つを残す。
#
#   model            : 分類に使ったモデル（と提供元）
#   classifier_*     : プロンプト・分類基準の版（分類器スクリプトと taxonomy の指紋）
#   input.raw_sha256 : 入力の指紋。同じ入力から同じ結果が出るかを後で確かめられる
#   sources          : 取得元。投稿ごとには入っているが回の単位では残っていなかった
#
# 過去の回にはこれが無い。さかのぼって埋めない（推測値を記録に混ぜない）。
# いつの回から必須になるかは scripts/verify_update_provenance.py が持つ。
# ---------------------------------------------------------------------------

PROVENANCE_SCHEMA_VERSION = 1
HERMES_CONFIG = Path.home() / ".hermes" / "config.yaml"
RECORD_REQUIRED_FIELDS = ("fetched_at", "query", "source")


def validate_record_fields(rows: list[dict[str, Any]], label: str) -> dict[str, int]:
    """投稿ごとの必須項目（取得日時・検索語・取得元）が全件そろっているか見る。

    自転車の青切符で 468件中116件が fetched_at / query / source 無しのまま
    正典に入っていた。欠けたまま通ってしまったから生まれた穴なので、ここで止める。
    """
    missing: dict[str, int] = {}
    for row in rows:
        for field in RECORD_REQUIRED_FIELDS:
            value = row.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                missing[field] = missing.get(field, 0) + 1
    if missing:
        detail = " / ".join(f"{field} {count}件" for field, count in sorted(missing.items()))
        raise ValueError(
            f"{label}: 投稿ごとの必須項目が欠けています（{detail}）。"
            f" 欠けたまま累積すると、どの投稿がいつ・どの検索語で・どこから来たか分からなくなります。"
        )
    return {"records": len(rows)}


def classifier_model(config_path: Path = HERMES_CONFIG) -> dict[str, str]:
    """既定モデルを設定から読む。分類器の明示的 --model は呼び出し側で優先する。"""
    if not config_path.exists():
        raise FileNotFoundError(
            f"分類モデルの設定が見つかりません: {config_path}。"
            f" どのモデルで分類したかを記録できないため中止します。"
        )
    value = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    model = value.get("model") if isinstance(value, dict) else None
    if not isinstance(model, dict) or not str(model.get("default") or "").strip():
        raise ValueError(f"{config_path} に model.default がありません")
    return {
        "name": str(model["default"]).strip(),
        "provider": str(model.get("provider") or "").strip(),
        "config_source": f"{config_path.name}:model.default",
    }


def model_override_from_args(classifier_args: list[str]) -> str | None:
    """分類器へ渡す引数の --model を取り出す（無ければ None）。"""
    override = None
    for index, argument in enumerate(classifier_args):
        if argument == "--model":
            if index + 1 >= len(classifier_args):
                raise ValueError("--model にモデル名がありません")
            override = classifier_args[index + 1]
        elif argument.startswith("--model="):
            override = argument.split("=", 1)[1]
    return override


def taxonomy_fingerprint(classifier: Path) -> str:
    """分類基準の版。分類器が宣言する ISSUES / STANCES の集合を指紋にする。"""
    issues, stances = classifier_schema(classifier)
    payload = json.dumps(
        {"issues": sorted(issues), "stances": sorted(stances)},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_provenance(
    root: Path,
    classifier: Path,
    raw_path: Path,
    raw_rows: list[dict[str, Any]],
    *,
    classified: bool,
    reused: bool = False,
    config_path: Path = HERMES_CONFIG,
    model_override: str | None = None,
) -> dict[str, Any]:
    if reused:
        # Historical classification metadata cannot be reconstructed from today's code.
        return {
            "schema_version": PROVENANCE_SCHEMA_VERSION,
            "model": {"name": None, "note": "保存済みの分類を再利用。実行時の記録が無いため不明。"} if classified else None,
            "classifier": None,
            "input": None,
            "sources": None,
        }
    sources: dict[str, int] = {}
    for row in raw_rows:
        key = str(row.get("source") or "unknown")
        sources[key] = sources.get(key, 0) + 1
    provenance: dict[str, Any] = {
        "schema_version": PROVENANCE_SCHEMA_VERSION,
        "classifier": {
            "script": classifier.relative_to(root).as_posix(),
            "script_sha256": _file_sha256(classifier),
            "taxonomy_sha256": taxonomy_fingerprint(classifier),
        },
        "input": {
            "raw_sha256": _file_sha256(raw_path),
            "raw_records": len(raw_rows),
        },
        "sources": dict(sorted(sources.items())),
    }
    provenance["model"] = classifier_model(config_path) if classified else None
    if classified and model_override:
        provenance["model"]["name"] = model_override
        provenance["model"]["config_source"] = "classifier_args:--model"
    return provenance


def saved_provenance(stage: Path, *, raw_path: Path | None = None,
                     result_path: Path | None = None) -> dict[str, Any] | None:
    """Read the original record, checking bindings without substituting current settings."""
    for name in ("classification-provenance.json", "report.json"):
        path = stage / name
        if not path.exists():
            continue
        value = json.loads(path.read_text(encoding="utf-8"))
        provenance = value if name == "classification-provenance.json" else value.get("provenance")
        if not isinstance(provenance, dict):
            continue
        if name == "classification-provenance.json" and not (provenance.get("output") or {}).get("classified_sha256"):
            raise ValueError("未完了の分類記録があります。別の更新回で再分類してください")
        for section, key, target in (
            ("input", "raw_sha256", raw_path or stage / "raw.json"),
            ("input", "new_sha256", stage / "new-only.json"),
            ("output", "classified_sha256", result_path or stage / "classified-wave.json"),
        ):
            expected = (provenance.get(section) or {}).get(key)
            if expected and (not target.exists() or _file_sha256(target) != expected):
                raise ValueError(f"保存済み分類の出所と {target.name} が一致しません")
        return provenance
    return None


def classify_wave(root: Path, classifier: Path, stage: Path,
                  raw: list[dict[str, Any]], new: list[dict[str, Any]],
                  *, resume: bool, classifier_args: list[str],
                  config_path: Path = HERMES_CONFIG) -> dict[str, Any]:
    """Keep provenance alongside the classification, including before interruption."""
    output = stage / "classified-wave.json"
    if resume and output.exists():
        rows = read_rows(output)
        if len(rows) != len(new) or {identity(row) for row in rows} != {identity(row) for row in new}:
            raise ValueError("分類途中の結果があります。モデル混在を避けるため停止します。別の更新回で再分類してください")
        return saved_provenance(stage) or build_provenance(
            root, classifier, stage / "raw.json", raw, classified=bool(new), reused=True)
    if resume and (stage / "classification-provenance.json").exists():
        raise ValueError("未完了の分類記録があります。別の更新回で再分類してください")
    model_override = model_override_from_args(classifier_args)
    provenance = build_provenance(root, classifier, stage / "raw.json", raw,
                                  classified=bool(new), config_path=config_path, model_override=model_override)
    provenance["input"]["new_sha256"] = _file_sha256(stage / "new-only.json")
    record = stage / "classification-provenance.json"
    write_json(record, provenance)
    if new:
        run([sys.executable, str(classifier), "--input", str(stage / "new-only.json"),
             "--output", str(stage / "classified-test.json"), "--markdown", str(stage / "classified-test.md"),
             "--limit", str(min(10, len(new))), *classifier_args], label="classify test")
        validate_classified(read_rows(stage / "classified-test.json"), classifier)
        run([sys.executable, str(classifier), "--input", str(stage / "new-only.json"),
             "--output", str(output), "--markdown", str(stage / "classified-wave.md"),
             *classifier_args], label="classify full")
        current = build_provenance(root, classifier, stage / "raw.json", raw,
                                   classified=True, config_path=config_path, model_override=model_override)
        current["input"]["new_sha256"] = _file_sha256(stage / "new-only.json")
        if current != provenance:
            # Never leave an apparently valid snapshot attached to potentially mixed output.
            provenance["model"] = {"name": None, "note": "分類中に設定・基準・入力が変更されたため不明"}
            write_json(record, provenance)
            raise ValueError("分類中に設定・基準・入力が変更されました。公開せず再確認してください")
    else:
        write_json(output, [])
    provenance["output"] = {"classified_sha256": _file_sha256(output)}
    write_json(record, provenance)
    return provenance


def validate_classified(rows: list[dict[str, Any]], classifier: Path) -> dict[str, int]:
    issues, stances = classifier_schema(classifier)
    malformed: list[str] = []
    errors = 0
    for index, row in enumerate(rows):
        value = classification(row)
        if value.get("error"):
            errors += 1
            continue
        if (
            value.get("main_issue") not in issues
            or value.get("stance") not in stances
            or not isinstance(value.get("confidence"), (int, float))
        ):
            malformed.append(str(index))
    if malformed:
        raise ValueError(f"形式不正または許可外ラベル: {len(malformed)}件")
    if rows and errors / len(rows) > 0.10:
        raise ValueError(f"分類エラー率が10%を超えました: {errors}/{len(rows)}")
    return {"classification_errors": errors}


def validate_sets(
    current: list[dict[str, Any]],
    raw: list[dict[str, Any]],
    new: list[dict[str, Any]],
    classified: list[dict[str, Any]],
) -> dict[str, Any]:
    current_ids = {identity(row) for row in current}
    raw_ids = {identity(row) for row in raw}
    new_ids = {identity(row) for row in new}
    classified_ids = {identity(row) for row in classified}
    duplicates = len(raw_ids & current_ids)
    candidate = current + classified
    candidate_ids = [identity(row) for row in candidate]
    checks = {
        "raw_equals_duplicates_plus_new": len(raw_ids) == duplicates + len(new_ids),
        "new_equals_classified": new_ids == classified_ids,
        "candidate_count": len(candidate) == len(current) + len(classified),
        "candidate_unique": len(candidate_ids) == len(set(candidate_ids)),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError("集合・件数検査に失敗: " + ", ".join(failed))
    return {
        "checks": checks,
        "raw": len(raw_ids),
        "duplicates": duplicates,
        "new": len(new_ids),
        "relevant": sum(bool(classification(row).get("is_relevant")) for row in classified),
        "opinions": sum(bool(classification(row).get("is_opinion")) for row in classified),
        "opinion_flag_available": any(
            classification(row).get("is_opinion") is not None for row in classified
        ),
        "candidate": len(candidate),
    }


def _same_or_write(source: Path, target: Path) -> bool:
    """既存履歴を上書きしない。新規作成した場合はTrue。"""
    if target.exists():
        if source.read_bytes() != target.read_bytes():
            raise FileExistsError(f"同じ日付の履歴が異なる内容で存在します: {target}")
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return True


def backup_private(root: Path, destination: Path) -> None:
    try:
        destination.resolve().relative_to(root.resolve())
    except ValueError:
        pass
    else:
        raise ValueError("バックアップ先はリポジトリ外を指定してください")
    run(
        [sys.executable, str(root / "scripts" / "backup_private_data.py"), "--dest", str(destination)],
        label="backup private data",
        root=root,
    )


def ensure_promotion_targets_clean(root: Path, themes: dict[str, dict[str, Any]]) -> None:
    """公開昇格が並行作業を取り込んだり巻き戻したりしないようにする。"""
    if not (root / ".git").exists():
        return
    paths = ["THEMES.yaml", "configs/theme-seo.json", "docs/index.html", "docs/sitemap.xml", "docs/robots.txt"]
    paths.extend(str(theme["html"]) for theme in themes.values() if theme.get("html"))
    dirty = any(
        subprocess.run(command, cwd=root).returncode
        for command in (
            ["git", "diff", "--quiet", "--", *paths],
            ["git", "diff", "--cached", "--quiet", "--", *paths],
        )
    )
    if dirty:
        raise ValueError("公開対象に未コミット差分があります。収集だけ行う場合は--promoteを外してください")


def archive_wave(
    root: Path,
    topic: str,
    current_date: str,
    stage: Path,
    report: dict[str, Any],
    backup_destination: Path,
    *,
    backup_func: Callable[[Path, Path], None] = backup_private,
) -> None:
    """非公開履歴を確定してバックアップ後、公開検証サマリを保存する。"""
    private = root / "social-samples" / "updates" / topic / current_date
    public = root / "data" / "verification" / "updates" / topic / current_date
    write_json(stage / "report.json", report)
    created: list[Path] = []
    try:
        for source_name, target_name in (
            ("raw.json", "raw.json"),
            ("classified-wave.json", "classified.json"),
            ("report.json", "report.json"),
        ):
            if _same_or_write(stage / source_name, private / target_name):
                created.append(private / target_name)
        backup_func(root, backup_destination)
    except Exception:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        if private.exists() and not any(private.iterdir()):
            private.rmdir()
        raise

    write_verification_file(stage / "raw.json", stage / "raw-verification.json")
    write_verification_file(stage / "classified-wave.json", stage / "classified-wave-verification.json")
    write_json(stage / "report-verification.json", {
        key: value for key, value in report.items() if key not in {"queries"}
    })
    for source_name, target_name in (
        ("raw-verification.json", "raw.json"),
        ("classified-wave-verification.json", "classified.json"),
        ("report-verification.json", "report.json"),
    ):
        _same_or_write(stage / source_name, public / target_name)


def prepare_archived_resume(
    root: Path,
    topic: str,
    current_date: str,
    stage: Path,
    current: list[dict[str, Any]],
    include_waves: list[str] | None = None,
) -> dict[str, Any] | None:
    """保存済み更新回を改変せず、現在の正典へ足せる分だけをstageへ戻す。

    収集後に別の更新回が正典へ統合されると、当時は新規だった投稿の一部が
    公開時点では重複になる。収集履歴は当時の事実として残し、累積候補だけを
    現在の正典に対して再重複判定する。

    include_waves を渡すと、まだ公開していない過去の更新回も同じ候補へ畳み込む。
    公開できない期間に収集だけが進むと更新回が溜まり、1回ずつ公開しようとすると
    途中の状態が「収集期限が過ぎている」で必ず落ちるため（自転車青切符でも
    2回分をまとめて統合した）。保管された更新回そのものは書き換えない。
    """
    dates = sorted(set(include_waves or []) | {current_date})
    archives = {
        date: {
            "raw": root / "social-samples" / "updates" / topic / date / "raw.json",
            "classified": root / "social-samples" / "updates" / topic / date / "classified.json",
            "report": root / "social-samples" / "updates" / topic / date / "report.json",
        }
        for date in dates
    }
    if not all(path.is_file() for paths in archives.values() for path in paths.values()):
        return None

    raw = read_rows(stage / "raw.json")
    raw_by_id = {identity(row): row for row in raw}
    archived_raw_ids = {
        identity(row) for paths in archives.values() for row in read_rows(paths["raw"])
    }
    if {identity(row) for row in raw} != archived_raw_ids:
        label = "・".join(dates)
        raise ValueError(f"{topic}: resume対象のrawが保存済み{label}更新回と一致しません")

    current_ids = {identity(row) for row in current}
    publishable: list[dict[str, Any]] = []
    classified_union: set[str] = set()
    seen = set(current_ids)
    wave_provenance = []
    for date in dates:
        paths = archives[date]
        archived_classified = read_rows(paths["classified"])
        original = json.loads(paths["report"].read_text(encoding="utf-8"))
        if not isinstance(original, dict):
            raise ValueError(f"{topic}: 保存済みreportがJSONオブジェクトではありません（{date}）")
        provenance = original.get("provenance")
        if isinstance(provenance, dict):
            for section, key, path in (("input", "raw_sha256", paths["raw"]),
                                       ("output", "classified_sha256", paths["classified"])):
                expected = (provenance.get(section) or {}).get(key)
                if expected and _file_sha256(path) != expected:
                    raise ValueError(f"{topic}: 保存済み {date} の {path.name} が出所記録と一致しません")
        wave_provenance.append({"date": date, "provenance": provenance})
        archived_ids = {identity(row) for row in archived_classified}
        raw_ids = {identity(row) for row in read_rows(paths["raw"])}
        if not archived_ids <= raw_ids:
            raise ValueError(f"{topic}: 保存済みclassified（{date}）にraw由来でない投稿があります")
        if not raw_ids - archived_ids <= current_ids:
            raise ValueError(f"{topic}: 保存時に除外された重複投稿を現在の正典で確認できません（{date}）")
        # 同じ投稿が複数の更新回で新規と判定されている（どの回も同じ正典と比べたため）。
        # 先に収集した回のものを残す。
        added = [row for row in archived_classified if identity(row) not in seen]
        seen |= {identity(row) for row in added}
        classified_union |= archived_ids
        publishable.extend(added)
    if {identity(row) for row in publishable} != classified_union - current_ids:
        raise ValueError(f"{topic}: 保存済み更新回から公開候補を再構成できません")

    write_json(stage / "new-only.json", [raw_by_id[identity(row)] for row in publishable])
    write_json(stage / "classified-wave.json", publishable)
    saved_report = json.loads(paths["report"].read_text(encoding="utf-8"))
    if not isinstance(saved_report, dict):
        raise ValueError(f"{topic}: 保存済みreportがJSONオブジェクトではありません")
    if len(dates) > 1:
        saved_report["provenance"] = {
            "schema_version": PROVENANCE_SCHEMA_VERSION,
            "model": None,
            "reused_waves": wave_provenance,
            "note": "複数の保存済み更新回から再構成。モデル・分類基準は各回の記録を参照。",
        }
    return saved_report


def previous_reports(root: Path, topic: str, before: str) -> list[dict[str, Any]]:
    reports: list[dict[str, Any]] = []
    base = root / "data" / "verification" / "updates" / topic
    for path in sorted(base.glob("*/report.json")):
        if path.parent.name < before:
            value = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(value, dict):
                reports.append(value)
    return reports


def new_opinion_count(report: dict[str, Any]) -> int:
    """周期判定に使う「今回の新規意見」件数。

    分類器が is_opinion を出力するテーマでは opinions がその件数になる。
    出力しないテーマ（憲法改正など）では opinions が常に0になり、何件集めても
    既定14日→28日へ流れてしまうため、新規件数そのものを代わりに使う。

    opinion_flag_available を持たない過去のレポートは、opinions が1件以上あれば
    出力ありとみなす（既存4テーマの履歴はこれで正しく判定できる）。
    """
    opinions = int(report.get("opinions", 0) or 0)
    available = report.get("opinion_flag_available")
    if available is None:
        available = opinions > 0
    return opinions if available else int(report.get("new", 0) or 0)


def next_collection_date(root: Path, topic: str, current_date: str, report: dict[str, Any]) -> str | None:
    previous = previous_reports(root, topic, current_date)
    latest = previous[-1] if previous else None
    new = int(report.get("new", 0))
    opinions = new_opinion_count(report)
    if new == 0 and latest and int(latest.get("new", -1)) == 0:
        return None
    if opinions < 20 and latest and new_opinion_count(latest) < 20:
        days = 28
    elif opinions >= 50:
        days = 7
    else:
        days = 14
    candidate = date.fromisoformat(current_date) + timedelta(days=days)
    return _avoid_collect_at_collision(root, topic, candidate).isoformat()


def _avoid_collect_at_collision(root: Path, topic: str, candidate: date) -> date:
    """他テーマと同じcollect_atにならないよう、必要なら1日ずつ後ろへずらす（前倒しはしない）。

    複数テーマの収集期限が同じ日に集中すると、その日の収集作業が重くなる
    （2026-09-22、1週間で8テーマが集中しうち3日が同日2テーマ重複だった）。
    """
    registry = root / "THEMES.yaml"
    if not registry.exists():
        return candidate
    themes = yaml.safe_load(registry.read_text(encoding="utf-8")).get("themes") or {}
    occupied: set[date] = set()
    for name, value in themes.items():
        if name == topic:
            continue
        other = value.get("collect_at")
        if isinstance(other, date):
            occupied.add(other)
        elif isinstance(other, str) and other:
            occupied.add(date.fromisoformat(other))
    while candidate in occupied:
        candidate += timedelta(days=1)
    return candidate


# 値が None のときは空欄にせず行ごと消す項目（ある間だけ意味を持つ印）
REMOVABLE_THEME_FIELDS = {"pending_wave"}


def _replace_theme_fields(text: str, topic: str, fields: dict[str, str | None]) -> str:
    pattern = rf"(^  {re.escape(topic)}:\n)(.*?)(?=^  [\w-]+:\n|\Z)"
    match = re.search(pattern, text, flags=re.MULTILINE | re.DOTALL)
    if not match:
        raise ValueError(f"THEMES.yamlにテーマがありません: {topic}")
    block = match.group(2)
    for key, value in fields.items():
        if value is None and key in REMOVABLE_THEME_FIELDS:
            block = re.sub(rf"^    {re.escape(key)}:.*\n", "", block, flags=re.MULTILINE)
            continue
        rendered = "" if value is None else value
        field_pattern = rf"(^    {re.escape(key)}:)[ \t]*[^#\n]*(.*$)"

        def replace_field(field_match: re.Match[str]) -> str:
            suffix = field_match.group(2)
            comment = f" {suffix}" if suffix else ""
            return f"{field_match.group(1)} {rendered}{comment}"

        block, count = re.subn(
            field_pattern, replace_field, block, count=1, flags=re.MULTILINE
        )
        if count == 0:
            anchor =re.search(r"^    refresh_at:.*$", block, flags=re.MULTILINE)
            if not anchor:
                raise ValueError(f"THEMES.yamlの挿入位置がありません: {topic}.{key}")
            block = block[:anchor.end()] + f"\n    {key}: {rendered}" + block[anchor.end():]
    return text[:match.start(2)] + block + text[match.end(2):]


def record_collection_schedule(root: Path, topic: str, current_date: str, next_date: str | None) -> None:
    path = root / "THEMES.yaml"
    text = _replace_theme_fields(
        path.read_text(encoding="utf-8"),
        topic,
        {
            "collect_at": next_date,
            "collect_mode": "event-driven" if next_date is None else "scheduled",
            "last_refresh_attempt_at": current_date,
        },
    )
    path.write_text(text, encoding="utf-8")


def publication_schedule_fields(next_date: str | None) -> dict[str, str | None]:
    """公開を終えた時点で進める予定日。収集と公開は同じセッションで行う（2026-09-25〜）。

    collect_at と refresh_at は同じ日にそろえ、未公開の更新回（pending_wave）を消す。
    収集だけで予定日を進めると、公開更新の予定日が収集より先に来て空振りの
    更新作業が生まれていた（皇室典範・憲法改正、2026-09-25）。
    """
    return {
        "collect_at": next_date,
        "refresh_at": next_date,
        "collect_mode": "event-driven" if next_date is None else "scheduled",
        "pending_wave": None,
    }


def publication_new_count(report: dict[str, Any]) -> int:
    """再開した保存回では、再取得結果0件ではなく保存済みの新規件数を公開表示へ使う。"""
    return int(report.get("saved_wave_new", report.get("new", 0)) or 0)


def record_pending_wave(root: Path, topic: str, current_date: str) -> None:
    """新規のある更新回を保存したが、まだ公開していないことを台帳に残す。

    collect_at は進めない。公開を終えるまで期限超過のまま見え続け、
    次のセッションは新しく集めずにこの回を公開まで仕上げる。
    """
    path = root / "THEMES.yaml"
    path.write_text(
        _replace_theme_fields(
            path.read_text(encoding="utf-8"),
            topic,
            {"pending_wave": current_date, "last_refresh_attempt_at": current_date},
        ),
        encoding="utf-8",
    )


def ensure_no_pending_wave(theme: dict[str, Any], topic: str, resume: bool) -> None:
    """未公開の更新回が残っているテーマでは、新しい収集を始めない。"""
    pending = theme.get("pending_wave")
    if pending and not resume:
        raise ValueError(
            f"{topic}: 未公開の更新回 {pending} があります。新しく集めずに、"
            f"その回を --resume で公開まで仕上げてください（DATA_REFRESH.md「収集と公開は同じセッションで」）"
        )


def record_refresh_attempt(root: Path, topic: str, current_date: str) -> None:
    """疎通・収集に失敗しても試行日は残し、collect_atは進めない。"""
    path = root / "THEMES.yaml"
    path.write_text(
        _replace_theme_fields(
            path.read_text(encoding="utf-8"),
            topic,
            {"last_refresh_attempt_at": current_date},
        ),
        encoding="utf-8",
    )


def sample_period(rows: list[dict[str, Any]]) -> str:
    values = [str(row.get("fetched_at") or "")[:10] for row in rows]
    if not values or any(not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) for value in values):
        return "unknown"
    return values[0] if min(values) == max(values) else f'"{min(values)}〜{max(values)}"'


def owner_confirmed_sample_period(theme: dict[str, Any], current_date: str) -> str:
    """Keep the owner-confirmed start while extending the bike collection window."""
    period = str(theme.get("sample_period") or "")
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})(?:〜\d{4}-\d{2}-\d{2})?", period)
    if theme.get("sample_period_source") != "owner_confirmed" or match is None:
        raise ValueError(f"オーナー確認済みの取得期間を更新できません: {period!r}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", current_date):
        raise ValueError(f"更新日が日付形式ではありません: {current_date!r}")
    start_date = match.group(1)
    return start_date if start_date == current_date else f"{start_date}〜{current_date}"


def update_seo_date(path: Path, topic: str, current_date: str) -> None:
    config = json.loads(path.read_text(encoding="utf-8"))
    theme = next(item for item in config["themes"] if item["id"] == topic)
    registry = path.parent.parent / "THEMES.yaml"
    if registry.exists():
        fields = parse_themes_yaml(registry)[topic]
        page_date = fields.get("page_updated_at")
        if page_date:
            from datetime import date
            current_date = max(date.fromisoformat(current_date), date.fromisoformat(page_date)).isoformat()
    theme["dateModified"] = current_date
    write_json(path, config)


def promote(
    root: Path,
    topic: str,
    current_date: str,
    stage: Path,
    report: dict[str, Any],
    adapter_targets: dict[Path, Path],
    backup_destination: Path,
    adapter: Any = None,
) -> None:
    from scripts.bukatsu_layout import enabled
    from scripts.koshitsu_layout import enabled as koshitsu_layout_enabled
    from scripts.fukushuto_layout import enabled as fukushuto_layout_enabled
    from scripts.ai_copyright_layout import enabled as ai_copyright_layout_enabled
    from scripts.constitutional_layout import enabled as constitutional_layout_enabled
    from scripts.bike_layout import enabled as bike_layout_enabled
    from scripts.elderly_layout import enabled as elderly_layout_enabled
    from scripts.nickname_layout import enabled as nickname_layout_enabled
    from scripts.henoko_layout import enabled as henoko_layout_enabled
    from scripts.consumption_tax_layout import enabled as consumption_tax_layout_enabled
    if (enabled(root) or koshitsu_layout_enabled(root) or fukushuto_layout_enabled(root)
            or ai_copyright_layout_enabled(root) or constitutional_layout_enabled(root) or bike_layout_enabled(root)
            or elderly_layout_enabled(root) or nickname_layout_enabled(root) or henoko_layout_enabled(root)
            or consumption_tax_layout_enabled(root)):
        raise ValueError("新デザインの更新は公開候補manifestを使ってください。旧昇格経路は使用できません。")
    adapter_targets = completion_targets(root, topic, stage, adapter_targets)
    themes = parse_themes_yaml(root / "THEMES.yaml")
    theme = themes[topic]
    canonical = root / str(theme["sample_file"])
    verification_path = theme.get("verification_file")
    verification = root / str(verification_path) if verification_path else None
    candidate = read_rows(stage / "cumulative-candidate.json")
    write_verification_file(stage / "cumulative-candidate.json", stage / "verification-candidate.json")

    targets = [
        canonical,
        root / "THEMES.yaml",
        root / "configs" / "theme-seo.json",
        root / "data" / "verification" / "sample-periods.json",
    ]
    if verification:
        targets.append(verification)
    targets.extend(root / relative for relative in adapter_targets)
    targets.extend(
        root / str(item["html"])
        for item in themes.values()
        if item.get("published") and item.get("html")
    )
    targets = list(dict.fromkeys(targets))
    targets.extend((root / "docs" / "index.html", root / "docs" / "sitemap.xml", root / "docs" / "robots.txt"))
    existing = {path for path in targets if path.exists()}
    rollback = stage / "promotion-backup"
    for path in targets:
        if path.exists():
            saved = rollback / path.relative_to(root)
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, saved)
    try:
        shutil.copy2(stage / "cumulative-candidate.json", canonical)
        if verification:
            shutil.copy2(stage / "verification-candidate.json", verification)
        for relative, source in adapter_targets.items():
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        next_date = (
            report["next_collect_at"]
            if "next_collect_at" in report
            else next_collection_date(root, topic, current_date, report)
        )
        registry = root / "THEMES.yaml"
        # sample_period_source: owner_confirmed のテーマは、オーナーが確定させた期間を正とする。
        # 上書きすると取得日を持たない古い行のせいで "unknown" になり、
        # verify_sample_periods.py の owner_confirmed 検査（日付形式であること）で必ず落ちる。
        fields = {
            "updated_at": current_date,
            "collect_delta": str(publication_new_count(report)),
            **publication_schedule_fields(next_date),
        }
        if theme.get("sample_period_source") != "owner_confirmed":
            fields["sample_period"] = sample_period(candidate)
        elif topic == "bike-blue-ticket":
            fields["sample_period"] = owner_confirmed_sample_period(theme, current_date)
        registry.write_text(
            _replace_theme_fields(
                registry.read_text(encoding="utf-8"),
                topic,
                fields,
            ),
            encoding="utf-8",
        )
        update_seo_date(root / "configs" / "theme-seo.json", topic, current_date)
        # 調査条件（取得元・期間・件数）はTHEMES.yamlの新しい値を読む。候補ページを組み立てる
        # build()の時点では台帳がまだ旧期間なので、昇格してからadapterに貼り直させる。
        finalize = getattr(adapter, "finalize", None)
        if finalize is not None:
            finalize(root, current_date)
        run([sys.executable, str(root / "scripts" / "sync_issue_counts.py"), topic], label="sync issue counts", root=root)
        run([sys.executable, str(root / "scripts" / "seo" / "apply_theme_trust.py")], label="apply SEO", root=root)
        run([sys.executable, str(root / "scripts" / "seo" / "apply_classroom_section.py")], label="apply classroom section", root=root)
        run([sys.executable, str(root / "scripts" / "sync_portal_stats.py")], label="sync portal", root=root)
        run([sys.executable, str(root / "scripts" / "seo" / "generate_seo_assets.py"), "--site-url", SITE_URL], label="generate sitemap", root=root)
        # 収集日の検証メタデータはGit管理側にあり、正典が増えると台帳のsample_periodと
        # ズレる。--generate は貼り直したうえで検証まで行うので、ここが不一致のゲートになる。
        run([sys.executable, str(root / "scripts" / "verify_sample_periods.py"), "--generate"], label="sync sample periods", root=root)
        run([sys.executable, str(root / "scripts" / "verify_theme_page.py")], label="verify themes", root=root)
        run([sys.executable, str(root / "scripts" / "verify_number_provenance.py")], label="verify number provenance", root=root)
        run([sys.executable, str(root / "scripts" / "verify_top_page.py")], label="verify portal", root=root)
        run([sys.executable, str(root / "scripts" / "seo" / "validate_theme_seo.py")], label="verify SEO", root=root)
        run([sys.executable, str(root / "scripts" / "build_data_sheet.py")], label="update DATA_SHEET", root=root)
        backup_private(root, backup_destination)
    except Exception:
        for path in targets:
            saved = rollback / path.relative_to(root)
            if saved.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(saved, path)
            elif path not in existing and path.is_file():
                path.unlink()
        raise


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _copy_candidate_tree(root: Path, stage: Path) -> Path:
    """候補を組み立てる隔離コピーを作る。

    承認前に docs/ や data/public/ を書き換えないため、昇格後に走っていた
    finalize / トップ / sitemap の生成をこのコピー内だけで実行する。`.staging`
    自体をコピー対象から外すので、コピー先が root の配下でも再帰しない。
    """
    candidate_root = stage / "public-candidate"
    if candidate_root.exists():
        shutil.rmtree(candidate_root)
    shutil.copytree(
        root,
        candidate_root,
        ignore=shutil.ignore_patterns(".git", ".staging", "node_modules", "__pycache__"),
    )
    from scripts.bukatsu_layout import materialize
    materialize(candidate_root)
    from scripts.koshitsu_layout import materialize as materialize_koshitsu
    materialize_koshitsu(candidate_root)
    from scripts.fukushuto_layout import materialize as materialize_fukushuto
    materialize_fukushuto(candidate_root)
    from scripts.ai_copyright_layout import materialize as materialize_ai_copyright
    materialize_ai_copyright(candidate_root)
    from scripts.constitutional_layout import materialize as materialize_constitutional
    materialize_constitutional(candidate_root)
    from scripts.bike_layout import materialize as materialize_bike
    materialize_bike(candidate_root)
    from scripts.elderly_layout import materialize as materialize_elderly
    materialize_elderly(candidate_root)
    from scripts.nickname_layout import materialize as materialize_nickname
    materialize_nickname(candidate_root)
    from scripts.henoko_layout import materialize as materialize_henoko
    materialize_henoko(candidate_root)
    from scripts.consumption_tax_layout import materialize as materialize_consumption_tax
    materialize_consumption_tax(candidate_root)
    return candidate_root


def preserve_other_theme_pages(root: Path, candidate_root: Path, themes: dict, topics: set[str], layout_targets: dict) -> None:
    """他テーマのレイアウト再生成による表示変化を今回の公開対象に混ぜない。"""
    for other, theme in themes.items():
        if other in topics:
            continue
        paths = [Path(str(theme.get("html") or "")), Path("data/page-sources") / f"{other}.html"]
        for path in paths:
            original = root / path
            if path in layout_targets and original.is_file():
                shutil.copy2(original, candidate_root / path)
                layout_targets.pop(path)


def prepare_public_candidate_bundle(
    root: Path,
    topic: str,
    current_date: str,
    stage: Path,
    report: dict[str, Any],
    adapter_targets: dict[Path, Path],
    adapter: Any,
) -> dict[Path, Path]:
    """累積候補から、承認対象となる公開物一式を隔離して生成する。

    ここで作ったバイト列だけをmanifestへ入れ、承認後は再生成しない。
    """
    adapter_targets = completion_targets(root, topic, stage, adapter_targets)
    candidate_root = _copy_candidate_tree(root, stage)
    themes = parse_themes_yaml(root / "THEMES.yaml")
    theme = themes[topic]
    canonical = Path(str(theme["sample_file"]))
    shutil.copy2(stage / "cumulative-candidate.json", candidate_root / canonical)
    if theme.get("verification_file"):
        write_verification_file(stage / "cumulative-candidate.json", stage / "verification-candidate.json")
        shutil.copy2(stage / "verification-candidate.json", candidate_root / str(theme["verification_file"]))
    for target, source in adapter_targets.items():
        destination = candidate_root / target
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)

    next_date = report.get("next_collect_at") or next_collection_date(root, topic, current_date, report)
    fields = {"updated_at": current_date, "collect_delta": str(publication_new_count(report)), **publication_schedule_fields(next_date)}
    if theme.get("sample_period_source") != "owner_confirmed":
        fields["sample_period"] = sample_period(read_rows(stage / "cumulative-candidate.json"))
    elif topic == "bike-blue-ticket":
        fields["sample_period"] = owner_confirmed_sample_period(theme, current_date)
    registry = candidate_root / "THEMES.yaml"
    registry.write_text(_replace_theme_fields(registry.read_text(encoding="utf-8"), topic, fields), encoding="utf-8")
    update_seo_date(candidate_root / "configs" / "theme-seo.json", topic, current_date)

    # 公開JSONを先に作る。finalize とページ件数同期はこの候補JSONだけを読む。
    for command in (
        [sys.executable, "scripts/build_public_registry.py", "--all"],
        [sys.executable, "scripts/verify_public_registry.py", "--public-only"],
    ):
        run(command, label="prepare public candidate", root=candidate_root)

    # finalize を候補コピーに対して実行し、従来の「昇格後だけ変わる」ページをなくす。
    finalize = getattr(adapter, "finalize", None)
    if finalize is not None:
        finalize(candidate_root, current_date)
    commands = [
        [sys.executable, "scripts/sync_issue_counts.py", topic],
        [sys.executable, "scripts/seo/apply_theme_trust.py"],
        [sys.executable, "scripts/seo/apply_classroom_section.py"],
        [sys.executable, "scripts/sync_portal_stats.py"],
        [sys.executable, "scripts/seo/generate_seo_assets.py", "--site-url", SITE_URL],
        [sys.executable, "scripts/verify_sample_periods.py", "--generate"],
    ]
    for command in commands:
        run(command, label="prepare public candidate", root=candidate_root)

    from scripts.bukatsu_layout import finish
    layout_targets = finish(candidate_root)
    from scripts.apply_theme_design import finish as finish_theme_design
    layout_targets.update(finish_theme_design(candidate_root))
    # 皇室典範の新デザインは、旧形式のページへの全処理（テーマ共通の見た目を含む）の後に適用する
    from scripts.koshitsu_layout import finish as finish_koshitsu_layout
    layout_targets.update(finish_koshitsu_layout(candidate_root))
    # 副首都の新デザインも同じ位置（旧形式のページへの全処理の後）で適用する
    from scripts.fukushuto_layout import finish as finish_fukushuto_layout
    layout_targets.update(finish_fukushuto_layout(candidate_root))
    # 生成AIと著作権の新デザインも同じ位置で適用する
    from scripts.ai_copyright_layout import finish as finish_ai_copyright_layout
    layout_targets.update(finish_ai_copyright_layout(candidate_root))
    # 憲法改正論議の新デザインも同じ位置で適用する
    from scripts.constitutional_layout import finish as finish_constitutional_layout
    layout_targets.update(finish_constitutional_layout(candidate_root))
    # 自転車の青切符の新デザインも同じ位置で適用する
    from scripts.bike_layout import finish as finish_bike_layout
    layout_targets.update(finish_bike_layout(candidate_root))
    # 高齢者免許返納の新デザインも同じ位置で適用する
    from scripts.elderly_layout import finish as finish_elderly_layout
    layout_targets.update(finish_elderly_layout(candidate_root))
    # 学校でのあだ名禁止の新デザインも同じ位置で適用する
    from scripts.nickname_layout import finish as finish_nickname_layout
    layout_targets.update(finish_nickname_layout(candidate_root))
    # 辺野古高校生死亡事故の新デザインも同じ位置で適用する
    from scripts.henoko_layout import finish as finish_henoko_layout
    layout_targets.update(finish_henoko_layout(candidate_root))
    # 消費税減税の新デザインも同じ位置で適用する
    from scripts.consumption_tax_layout import finish as finish_consumption_tax_layout
    layout_targets.update(finish_consumption_tax_layout(candidate_root))
    preserve_other_theme_pages(root, candidate_root, themes, {topic}, layout_targets)
    if topic == "bike-blue-ticket":
        prototype = Path("quality/prototypes/bike-blue-ticket-release")
        for command in (
            [sys.executable, "scripts/build_articles.py"],
            [sys.executable, "scripts/build_adoption_registry.py"],
            [sys.executable, "scripts/build_bike_redesign.py", "--mode", "release",
             "--output-dir", str(prototype)],
        ):
            run(command, label="prepare bike companion artifacts", root=candidate_root)
        companions = [
            Path("data/verification/adoption/registry.json"),
            prototype / "bike-blue-ticket-reaction-map.html",
            prototype / "build-manifest.json",
            *[path.relative_to(candidate_root) for path in (candidate_root / "docs/articles").glob("bike-*.html")],
        ]
        layout_targets.update({path: candidate_root / path for path in companions
                               if (candidate_root / path).read_bytes() != (root / path).read_bytes()})
    # 最終レイアウト後の見出しを使って注目枠とトップを作り、台帳も揃える。
    for command in ([sys.executable, "scripts/refresh_featured_slots.py"],
                    [sys.executable, "scripts/build_top_page.py"],
                    [sys.executable, "scripts/build_data_sheet.py"]):
        run(command, label="prepare public candidate", root=candidate_root)

    # 公開候補として変わり得るものをすべて固定する。全テーマJSONはcatalogの入力でもあるため含める。
    # docs/data/ と docs/llms.txt は課題77 案1: data/public/ の写し・AI向け要約で、
    # ここに足し忘れると候補コピー内では生成されても本番へは反映されない。
    targets = [
        canonical,
        Path("THEMES.yaml"),
        Path("GROWTH.yaml"),
        Path("configs/theme-seo.json"),
        Path("data/verification/sample-periods.json"),
        Path("DATA_SHEET.md"),
        Path("data/public/catalog.json"),
        Path("docs/data/catalog.json"),
        Path("docs/llms.txt"),
        Path("docs/index.html"), Path("docs/first-view-recent.json"), Path("docs/sitemap.xml"), Path("docs/robots.txt"),
        *[Path("data/public/themes") / path.name for path in sorted((candidate_root / "data/public/themes").glob("*.json"))],
        *[Path("docs/data/themes") / path.name for path in sorted((candidate_root / "docs/data/themes").glob("*.json"))],
        *adapter_targets.keys(),
        *layout_targets.keys(),
    ]
    if theme.get("verification_file"):
        targets.append(Path(str(theme["verification_file"])))
    return {target: candidate_root / target for target in dict.fromkeys(targets)}


def prepare_promotion_manifest(
    root: Path,
    topic: str,
    current_date: str,
    run_id: str,
    stage: Path,
    report: dict[str, Any],
    adapter_targets: dict[Path, Path],
) -> dict[str, Any]:
    """Bind an approval candidate to exact staged bytes without mutating public files."""
    adapter_targets = completion_targets(root, topic, stage, adapter_targets)
    write_verification_file(stage / "cumulative-candidate.json", stage / "verification-candidate.json")
    files_by_target = {
        str(parse_themes_yaml(root / "THEMES.yaml")[topic]["sample_file"]): {
            "role": "canonical",
            "target": str(parse_themes_yaml(root / "THEMES.yaml")[topic]["sample_file"]),
            "source": str((stage / "cumulative-candidate.json").relative_to(root)),
        }
    }
    for target, source in adapter_targets.items():
        files_by_target[str(target)] = {
            "role": "public_artifact",
            "target": str(target),
            "source": str(source.relative_to(root)),
        }
    files = list(files_by_target.values())
    for item in files:
        source = root / item["source"]
        if not source.is_file():
            raise FileNotFoundError(f"公開候補がありません: {source}")
        item["sha256"] = _file_sha256(source)
        item["bytes"] = source.stat().st_size
    manifest = {
        "version": 1,
        "status": "prepared",
        "topic": topic,
        "date": current_date,
        "run_id": run_id,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "report": {
            "raw": report.get("raw"),
            "new": publication_new_count(report),
            "opinions": (report.get("opinions") if report.get("body_review")
                         else report.get("saved_wave_opinions", report.get("opinions"))),
            "next_collect_at": report.get("next_collect_at"),
        },
        "files": files,
    }
    canonical = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    manifest["manifest_sha256"] = hashlib.sha256(canonical).hexdigest()
    path = stage / "promotion-manifest.json"
    manifest["manifest_path"] = str(path.relative_to(root))
    write_json(path, manifest)
    return manifest


def load_promotion_manifest(root: Path, stage: Path, topic: str, current_date: str, run_id: str) -> tuple[dict[str, Any], dict[Path, Path]]:
    path = stage / "promotion-manifest.json"
    if not path.is_file():
        raise FileNotFoundError("承認対象の promotion-manifest.json がありません。先に --prepare-promotion を実行してください")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if (manifest.get("topic"), manifest.get("date"), manifest.get("run_id")) != (topic, current_date, run_id):
        raise ValueError("manifest のテーマ・日付・run-id が今回の公開対象と一致しません")
    unsigned = {key: value for key, value in manifest.items() if key not in {"manifest_sha256", "manifest_path"}}
    canonical = json.dumps(unsigned, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    expected_manifest_hash = hashlib.sha256(canonical).hexdigest()
    if manifest.get("manifest_sha256") != expected_manifest_hash:
        raise ValueError("promotion-manifest.json が準備後に変更されています。公開候補を作り直してください")
    targets: dict[Path, Path] = {}
    for item in manifest.get("files") or []:
        source = (root / str(item["source"])).resolve()
        try:
            source.relative_to(root.resolve())
        except ValueError as exc:
            raise ValueError("manifest の候補ファイルがリポジトリ外を指しています") from exc
        if not source.is_file() or _file_sha256(source) != item.get("sha256"):
            raise ValueError(f"承認後に公開候補が変わりました: {item.get('source')}")
        targets[Path(str(item["target"]))] = source
    if not targets:
        raise ValueError("manifest に公開候補がありません")
    return manifest, targets


def apply_manifest_targets(root: Path, stage: Path, targets: dict[Path, Path], backup_destination: Path) -> None:
    """manifestで固定した候補をそのまま適用し、途中失敗なら戻す。"""
    validate_application(root, targets)
    rollback = stage / "promotion-backup"
    existing = {target for target in targets if (root / target).exists()}
    for target in targets:
        destination = root / target
        if destination.exists():
            saved = rollback / target
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(destination, saved)
    try:
        for target, source in targets.items():
            destination = root / target
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        for command, label in (
            ([sys.executable, str(root / "scripts/verify_public_registry.py"), "--against-private"], "verify public registry"),
            ([sys.executable, str(root / "scripts/verify_theme_page.py")], "verify themes"),
            ([sys.executable, str(root / "scripts/verify_number_provenance.py")], "verify number provenance"),
            ([sys.executable, str(root / "scripts/verify_update_provenance.py")], "verify update provenance"),
            ([sys.executable, str(root / "scripts/verify_top_page.py"), "--allow-overdue-collect"], "verify portal"),
            ([sys.executable, str(root / "scripts/seo/validate_theme_seo.py")], "verify SEO"),
        ):
            run(command, label=label, root=root)
        backup_private(root, backup_destination)
    except Exception:
        for target in targets:
            destination = root / target
            saved = rollback / target
            if saved.exists():
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(saved, destination)
            elif target not in existing and destination.is_file():
                destination.unlink()
        raise


# ------------------------------------------------------------------
# 課題59: 複数テーマを1つの公開候補として統合する。
#
# 通常の prepare_public_candidate_bundle はテーマ1件ぶんの隔離コピーを作り、
# その中で docs/index.html・sitemap・catalog 等の「全テーマ共有ファイル」まで
# 再生成する。同じ日に2テーマ以上が別々にこれをやると、後から適用した側の
# 共有ファイルには先に適用した側の新しいデータが入っておらず、適用した瞬間に
# 合計値が巻き戻る。以下は、複数テーマの正典更新を1つの隔離コピーへ先にまとめ、
# 共有ファイルの再生成をその後に1回だけ行うことでこれを避ける。
def prepare_public_candidate_bundle_multi(
    root: Path,
    entries: list[dict[str, Any]],
    current_date: str,
    combined_stage: Path,
) -> dict[Path, Path]:
    """複数テーマぶんの累積候補を1つの候補コピーへまとめ、共有ファイルを1回だけ再生成する。

    entries の各要素は {"topic", "stage", "report", "adapter_targets", "adapter"} を持つ。
    戻り値は適用対象ファイルの辞書（候補コピーは combined_stage / "public-candidate" に残る）。
    """
    if not entries:
        raise ValueError("entries が空です。1件以上のテーマを指定してください")
    entries = [{**entry, "adapter_targets": completion_targets(
        root, entry["topic"], entry["stage"], entry["adapter_targets"])} for entry in entries]
    candidate_root = _copy_candidate_tree(root, combined_stage)
    themes = parse_themes_yaml(root / "THEMES.yaml")
    per_topic_targets: dict[Path, Path] = {}

    for entry in entries:
        topic = entry["topic"]
        stage = entry["stage"]
        report = entry["report"]
        wave_date = report.get("date", current_date)
        adapter_targets = entry["adapter_targets"]
        theme = themes[topic]

        canonical = Path(str(theme["sample_file"]))
        shutil.copy2(stage / "cumulative-candidate.json", candidate_root / canonical)
        per_topic_targets[canonical] = candidate_root / canonical
        if theme.get("verification_file"):
            write_verification_file(stage / "cumulative-candidate.json", stage / "verification-candidate.json")
            verification = Path(str(theme["verification_file"]))
            shutil.copy2(stage / "verification-candidate.json", candidate_root / verification)
            per_topic_targets[verification] = candidate_root / verification
        for target, source in adapter_targets.items():
            destination = candidate_root / target
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            per_topic_targets[target] = destination

        next_date = report.get("next_collect_at") or next_collection_date(root, topic, wave_date, report)
        fields = {"updated_at": wave_date, "collect_delta": str(publication_new_count(report)), **publication_schedule_fields(next_date)}
        if theme.get("sample_period_source") != "owner_confirmed":
            fields["sample_period"] = sample_period(read_rows(stage / "cumulative-candidate.json"))
        elif topic == "bike-blue-ticket":
            fields["sample_period"] = owner_confirmed_sample_period(theme, wave_date)
        registry = candidate_root / "THEMES.yaml"
        registry.write_text(_replace_theme_fields(registry.read_text(encoding="utf-8"), topic, fields), encoding="utf-8")
        update_seo_date(candidate_root / "configs" / "theme-seo.json", topic, wave_date)

    # ここまでで全テーマぶんのTHEMES.yaml・theme-seo.json・正典が候補コピーに揃った。
    # 以降の共有ファイル再生成は、テーマ数に関わらずここで1回だけ実行する。
    for command in (
        [sys.executable, "scripts/build_public_registry.py", "--all"],
        [sys.executable, "scripts/verify_public_registry.py", "--public-only"],
    ):
        run(command, label="prepare public candidate (multi)", root=candidate_root)

    for entry in entries:
        finalize = getattr(entry.get("adapter"), "finalize", None)
        if finalize is not None:
            finalize(candidate_root, entry["report"].get("date", current_date))

    commands = [
        [sys.executable, "scripts/sync_issue_counts.py"],  # 引数なし = 全テーマを対象にする
        [sys.executable, "scripts/seo/apply_theme_trust.py"],
        [sys.executable, "scripts/seo/apply_classroom_section.py"],
        [sys.executable, "scripts/sync_portal_stats.py"],
        [sys.executable, "scripts/seo/generate_seo_assets.py", "--site-url", SITE_URL],
        [sys.executable, "scripts/verify_sample_periods.py", "--generate"],
    ]
    for command in commands:
        run(command, label="prepare public candidate (multi)", root=candidate_root)

    from scripts.bukatsu_layout import finish
    layout_targets = finish(candidate_root)
    from scripts.apply_theme_design import finish as finish_theme_design
    layout_targets.update(finish_theme_design(candidate_root))
    from scripts.koshitsu_layout import finish as finish_koshitsu_layout
    layout_targets.update(finish_koshitsu_layout(candidate_root))
    from scripts.fukushuto_layout import finish as finish_fukushuto_layout
    layout_targets.update(finish_fukushuto_layout(candidate_root))
    from scripts.ai_copyright_layout import finish as finish_ai_copyright_layout
    layout_targets.update(finish_ai_copyright_layout(candidate_root))
    from scripts.constitutional_layout import finish as finish_constitutional_layout
    layout_targets.update(finish_constitutional_layout(candidate_root))
    from scripts.bike_layout import finish as finish_bike_layout
    layout_targets.update(finish_bike_layout(candidate_root))
    from scripts.elderly_layout import finish as finish_elderly_layout
    layout_targets.update(finish_elderly_layout(candidate_root))
    from scripts.nickname_layout import finish as finish_nickname_layout
    layout_targets.update(finish_nickname_layout(candidate_root))
    from scripts.henoko_layout import finish as finish_henoko_layout
    layout_targets.update(finish_henoko_layout(candidate_root))
    from scripts.consumption_tax_layout import finish as finish_consumption_tax_layout
    layout_targets.update(finish_consumption_tax_layout(candidate_root))
    preserve_other_theme_pages(root, candidate_root, themes, {entry["topic"] for entry in entries}, layout_targets)
    per_topic_targets.update(layout_targets)
    for command in ([sys.executable, "scripts/refresh_featured_slots.py"],
                    [sys.executable, "scripts/build_top_page.py"],
                    [sys.executable, "scripts/build_data_sheet.py"]):
        run(command, label="prepare public candidate (multi)", root=candidate_root)

    # 課題77 案1のdocs/data・docs/llms.txtを含め、共有ファイルは全テーマ分を1回だけ固定する。
    shared_targets = [
        Path("THEMES.yaml"),
        Path("configs/theme-seo.json"),
        Path("data/verification/sample-periods.json"),
        Path("DATA_SHEET.md"),
        Path("data/public/catalog.json"),
        Path("docs/data/catalog.json"),
        Path("docs/llms.txt"),
        Path("docs/index.html"), Path("docs/first-view-recent.json"), Path("docs/sitemap.xml"), Path("docs/robots.txt"),
        *[Path("data/public/themes") / path.name for path in sorted((candidate_root / "data/public/themes").glob("*.json"))],
        *[Path("docs/data/themes") / path.name for path in sorted((candidate_root / "docs/data/themes").glob("*.json"))],
    ]
    all_targets = dict(per_topic_targets)
    for target in shared_targets:
        source = candidate_root / target
        if source.is_file():
            all_targets[target] = source
    return all_targets


def prepare_multi_promotion_manifest(
    root: Path,
    entries: list[dict[str, Any]],
    current_date: str,
    stage: Path,
    targets: dict[Path, Path],
) -> dict[str, Any]:
    """複数テーマぶんの承認候補を1つのmanifestへ束ねる。

    単独テーマ版 (prepare_promotion_manifest) は topic/run_id を単数で持つが、
    こちらは topics を配列で持つ。適用時にこの配列と完全一致しない適用要求は拒否する
    （個別候補の混在適用を防ぐ。課題59やること3）。
    """
    validate_application(root, targets)
    files = []
    for target, source in sorted(targets.items(), key=lambda item: str(item[0])):
        if not source.is_file():
            raise FileNotFoundError(f"公開候補がありません: {source}")
        files.append(
            {
                "target": str(target),
                "source": str(source.relative_to(root)),
                "sha256": _file_sha256(source),
                "bytes": source.stat().st_size,
            }
        )
    manifest = {
        "version": 1,
        "status": "prepared",
        "date": current_date,
        "topics": [
            {
                "topic": entry["topic"],
                "run_id": entry["run_id"],
                "report": {
                    "raw": entry["report"].get("raw"),
                    "date": entry["report"].get("date", current_date),
                    "new": publication_new_count(entry["report"]),
                    "opinions": (entry["report"].get("opinions") if entry["report"].get("body_review")
                                 else entry["report"].get("saved_wave_opinions", entry["report"].get("opinions"))),
                    "next_collect_at": entry["report"].get("next_collect_at"),
                },
            }
            for entry in entries
        ],
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "files": files,
    }
    canonical = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    manifest["manifest_sha256"] = hashlib.sha256(canonical).hexdigest()
    path = stage / "promotion-manifest.json"
    manifest["manifest_path"] = str(path.relative_to(root))
    write_json(path, manifest)
    return manifest


def load_multi_promotion_manifest(
    root: Path, stage: Path, expected: list[tuple[str, str]], current_date: str
) -> tuple[dict[str, Any], dict[Path, Path]]:
    """複数テーマ版のmanifest読み込み・検証。expected は [(topic, run_id), ...]。

    manifestに束ねられたテーマ・run-idの集合が expected と完全一致しないと拒否する。
    「3テーマぶんの承認を得たのに1テーマだけ適用する」といった混在適用はここで止まる。
    """
    path = stage / "promotion-manifest.json"
    if not path.is_file():
        raise FileNotFoundError("承認対象の promotion-manifest.json がありません。先に多テーマ版のprepareを実行してください")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("date") != current_date:
        raise ValueError("manifest の日付が今回の公開対象と一致しません")
    actual = {(item["topic"], item["run_id"]) for item in manifest.get("topics") or []}
    if actual != set(expected):
        raise ValueError(
            "manifest に束ねられたテーマ・run-idが適用要求と一致しません。"
            f"期待: {sorted(expected)} / manifest: {sorted(actual)}。"
            "個別候補を混在適用しようとしていないか確認してください"
        )
    unsigned = {key: value for key, value in manifest.items() if key not in {"manifest_sha256", "manifest_path"}}
    canonical = json.dumps(unsigned, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if manifest.get("manifest_sha256") != hashlib.sha256(canonical).hexdigest():
        raise ValueError("promotion-manifest.json が準備後に変更されています。公開候補を作り直してください")
    targets: dict[Path, Path] = {}
    for item in manifest.get("files") or []:
        target = Path(str(item["target"]))
        source = (root / str(item["source"])).resolve()
        try:
            source.relative_to(root.resolve())
        except ValueError as exc:
            raise ValueError("manifest の候補ファイルがリポジトリ外を指しています") from exc
        if not source.is_file() or _file_sha256(source) != item.get("sha256"):
            raise ValueError(f"承認後に公開候補が変わりました: {target}")
        targets[target] = source
    if not targets:
        raise ValueError("manifest に公開候補がありません")
    return manifest, targets


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--backup-dest", type=Path, required=True)
    parser.add_argument("--run-id", default=datetime.now().strftime("%Y%m%d_%H%M%S"))
    parser.add_argument("--wait-ms", default="5000")
    parser.add_argument("--skip-smoke", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--include-wave",
        action="append",
        default=[],
        metavar="YYYY-MM-DD",
        help="まだ公開していない過去の更新回も同じ候補へ畳み込む（--resume と併用。複数回指定可）",
    )
    parser.add_argument("--promote", action="store_true")
    parser.add_argument(
        "--prepare-promotion",
        action="store_true",
        help="公開候補とハッシュmanifestだけを作り、正典・公開ページは変更しない",
    )
    parser.add_argument(
        "--apply-promotion",
        action="store_true",
        help="--prepare-promotionで固定した候補をハッシュ確認後に公開へ反映する",
    )
    parser.add_argument(
        "--allow-taxonomy-mismatch",
        action="store_true",
        help="正典と分類器の taxonomy が違っても更新回の保管だけ行う（公開は不可）",
    )
    args = parser.parse_args()
    date.fromisoformat(args.date)
    selected_modes = sum(bool(value) for value in (args.promote, args.prepare_promotion, args.apply_promotion))
    if selected_modes > 1:
        raise ValueError("--promote / --prepare-promotion / --apply-promotion は同時に指定できません")
    if (args.prepare_promotion or args.apply_promotion) and not args.resume:
        raise ValueError("承認前後の公開処理は保存済み更新回を使うため --resume と併用してください")

    themes = parse_themes_yaml()
    pipelines = load_pipeline_config()
    if args.topic not in themes or args.topic not in pipelines:
        raise ValueError(f"未設定のテーマです: {args.topic}")
    theme = themes[args.topic]
    pipeline = pipelines[args.topic]
    if args.include_wave and not args.resume:
        raise ValueError("--include-wave は保存済み更新回を畳み込む指定なので --resume と併用してください")
    if args.date in args.include_wave:
        raise ValueError("--include-wave に --date と同じ日付は指定できません")
    ensure_no_pending_wave(theme, args.topic, args.resume)
    promotion_preflight_error: ValueError | None = None
    if args.promote or args.apply_promotion:
        try:
            ensure_promotion_targets_clean(ROOT, themes)
        except ValueError as exc:
            # 収集窓を失わないよう、データ層は最後まで実行してから公開だけを止める。
            promotion_preflight_error = exc
    canonical = ROOT / str(theme.get("sample_file") or "")
    refresh_config = ROOT / str(theme.get("refresh_config") or "")
    classifier = ROOT / pipeline["classifier"]
    classifier_args = [str(value) for value in (pipeline.get("classifier_args") or [])]
    for label, path in (("sample_file", canonical), ("refresh_config", refresh_config), ("classifier", classifier)):
        if not path.is_file():
            raise FileNotFoundError(f"{args.topic}: {label}がありません: {path}")
    try:
        args.backup_dest.resolve().relative_to(ROOT.resolve())
    except ValueError:
        pass
    else:
        raise ValueError("--backup-destはリポジトリ外を指定してください")

    if not args.resume:
        # 収集・分類の前に、分類モデルが configs/classifier-pin.yaml の固定と一致するか見る。
        # 保存済みの回を使う --resume 系は、その回の記録（provenance）を尊重するので対象外。
        planned_model = classifier_model()
        override = model_override_from_args(classifier_args)
        if override:
            planned_model["name"] = override
        enforce_pin(ROOT, args.topic, args.date, planned_model, stage="before-collect")

    stage = ROOT / ".staging" / "refresh" / args.topic / args.run_id
    if stage.exists() and not args.resume:
        raise FileExistsError(stage)
    stage.mkdir(parents=True, exist_ok=args.resume)
    timings_path = stage / "timings.json"
    timings: dict[str, float] = json.loads(timings_path.read_text(encoding="utf-8")) if args.resume and timings_path.exists() else {}
    current = read_rows(canonical)
    queries = load_queries(refresh_config)

    taxonomy = taxonomy_continuity(current, classifier)
    if not taxonomy["compatible"]:
        if taxonomy["canonical_without_main_issue"]:
            reason = f"{canonical.name} に main_issue がない（論点別に累積できない）"
        else:
            parts = []
            if taxonomy["unknown_issues"]:
                parts.append(f"論点 {taxonomy['unknown_issues']}")
            if taxonomy["unknown_stances"]:
                parts.append(f"立場 {taxonomy['unknown_stances']}")
            reason = f"正典にある {' / '.join(parts)} を分類器が生成しない"
        message = (
            f"{args.topic}: 正典と分類器の taxonomy が一致しません。{reason}。"
            f" このまま累積すると同義ラベルが分裂します。正典を単一 taxonomy へ再分類してから実行するか、"
            f" 更新回の保管だけが目的なら --allow-taxonomy-mismatch を付けてください（--promote は使えません）。"
        )
        if not args.allow_taxonomy_mismatch:
            raise ValueError(message)
        if args.promote or args.prepare_promotion or args.apply_promotion:
            raise ValueError(f"{args.topic}: taxonomy不一致のまま公開候補を作成・反映できません")
        print(f"WARN {message}")

    record_refresh_attempt(ROOT, args.topic, args.date)

    if not args.resume and not args.skip_smoke:
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix=f"{args.topic}-smoke-") as directory:
            fetch(ROOT, queries[:1], Path(directory) / "smoke.json", args.wait_ms)
        timings["smoke_seconds"] = round(time.monotonic() - started, 2)
        write_json(timings_path, timings)

    archived_report: dict[str, Any] | None = None
    if args.resume:
        raw = read_rows(stage / "raw.json")
        validate_record_fields(raw, f"{args.topic} {args.date} 保存済み収集結果")
        new = read_rows(stage / "new-only.json")
        archived_report = prepare_archived_resume(
            ROOT, args.topic, args.date, stage, current, args.include_wave
        )
        if archived_report is not None:
            new = read_rows(stage / "new-only.json")
    else:
        started = time.monotonic()
        fetch(ROOT, queries, stage / "raw.json", args.wait_ms)
        raw = unique(read_rows(stage / "raw.json"))
        validate_record_fields(raw, f"{args.topic} {args.date} 収集結果")
        write_json(stage / "raw.json", raw)
        current_ids = {identity(row) for row in current}
        new = [row for row in raw if identity(row) not in current_ids]
        write_json(stage / "new-only.json", new)
        timings["fetch_seconds"] = round(time.monotonic() - started, 2)
        write_json(timings_path, timings)

    started = time.monotonic()
    reused_wave = args.resume and (stage / "classified-wave.json").exists()
    if archived_report is not None:
        # Archive reconstruction may select subsets or combine waves. Keep each original
        # record attached to its wave; never describe the combination with today's model.
        provenance = archived_report.get("provenance") or build_provenance(
            ROOT, classifier, stage / "raw.json", raw, classified=bool(new), reused=True)
    else:
        provenance = classify_wave(ROOT, classifier, stage, raw, new, resume=args.resume,
                                   classifier_args=classifier_args)
    if not reused_wave and archived_report is None:
        timings["classify_seconds"] = round(time.monotonic() - started, 2)
        write_json(timings_path, timings)
    if not new:
        write_json(stage / "classified-wave.json", [])
        report = {
            "status": "validated-no-new-records",
            "topic": args.topic,
            "date": args.date,
            "run_id": args.run_id,
            "raw": len(raw),
            "new": 0,
            "relevant": 0,
            "opinions": 0,
            "queries": queries,
            "taxonomy": taxonomy,
            "timings": timings,
        }
    else:
        classified = read_rows(stage / "classified-wave.json")
        quality = validate_classified(classified, classifier)
        report = validate_sets(current, raw, new, classified)
        report.update(quality)
        report.update({
            "status": "validated",
            "topic": args.topic,
            "date": args.date,
            "run_id": args.run_id,
            "queries": queries,
            "taxonomy": taxonomy,
            "timings": timings,
        })

    classified = read_rows(stage / "classified-wave.json")
    report["provenance"] = provenance
    if archived_report is None and not args.resume and new:
        # 実際に記録されたモデルも固定と照合する（分類中に設定が変わった場合の取りこぼし防止）。
        enforce_pin(ROOT, args.topic, args.date, provenance.get("model"), stage="after-classify")
    if archived_report is None:
        try:
            from .verify_update_provenance import REQUIRED_FROM, _missing_provenance
        except ImportError:
            from verify_update_provenance import REQUIRED_FROM, _missing_provenance
        if args.date >= REQUIRED_FROM:
            problems = _missing_provenance(report)
            if problems:
                raise ValueError("出所記録が不十分なため更新回を確定できません: " + " / ".join(problems))
    write_json(stage / "cumulative-candidate.json", current + classified)
    if archived_report is not None:
        report["next_collect_at"] = archived_report.get("next_collect_at")
        report["saved_wave_new"] = int(archived_report.get("new", 0) or 0)
        report["saved_wave_opinions"] = int(archived_report.get("opinions", 0) or 0)
    else:
        report["next_collect_at"] = next_collection_date(ROOT, args.topic, args.date, report)
        archive_wave(ROOT, args.topic, args.date, stage, report, args.backup_dest)
        if int(report.get("new", 0) or 0) == 0 or args.allow_taxonomy_mismatch:
            # 公開するものが無い回（新規0件）と、公開できない回（taxonomy不一致の保管だけ）は
            # ここで完結するので予定日を進める。
            record_collection_schedule(ROOT, args.topic, args.date, report["next_collect_at"])
        else:
            record_pending_wave(ROOT, args.topic, args.date)
    report["status"] = "archived"
    write_json(stage / "report.json", report)
    if args.topic == "bike-blue-ticket" and (args.promote or args.prepare_promotion or args.apply_promotion):
        # The bike classifier intentionally retains the complete automated wave. Only a
        # separate body-review record may decide which rows enter the canonical sample.
        plan = stage / "review-plan.json"
        update = ROOT / "data" / "bike-blue-ticket_editorial-updates" / f"{args.date.replace('-', '')}.json"
        if not plan.is_file() or not update.is_file():
            raise FileNotFoundError(
                "自転車の公開候補には本文確認済みのreview-plan.jsonとeditorial-updateが必要です: "
                f"{plan} / {update}"
            )
        try:
            from .build_bike_refresh_candidate import build as build_bike_reviewed_candidate
        except ImportError:
            from build_bike_refresh_candidate import build as build_bike_reviewed_candidate
        build_bike_reviewed_candidate(ROOT, stage, plan, update)
        report = json.loads((stage / "report.json").read_text(encoding="utf-8"))
    report["status"] = "archived"
    write_json(stage / "report.json", report)

    if args.promote or args.prepare_promotion or args.apply_promotion:
        adapter_name = pipeline.get("adapter")
        if not adapter_name or theme.get("page_update_mode") != "adapter":
            raise ValueError(f"{args.topic}: 更新回は保存済みですが、page adapterがないため公開できません")
        adapter = load_adapter(adapter_name)
        review_candidate = getattr(adapter, "review_candidate", None)
        if review_candidate is not None and not args.apply_promotion:
            review_candidate(ROOT, stage, args.date, report)
            write_json(stage / "report.json", report)

    if args.prepare_promotion:
        adapter_targets = adapter.build(ROOT, stage, args.date)
        public_targets = prepare_public_candidate_bundle(
            ROOT, args.topic, args.date, stage, report, adapter_targets, adapter
        )
        manifest = prepare_promotion_manifest(ROOT, args.topic, args.date, args.run_id, stage, report, public_targets)
        report["status"] = "prepared"
        report["promotion_manifest"] = manifest["manifest_path"]
        report["promotion_manifest_sha256"] = manifest["manifest_sha256"]
        write_json(stage / "report.json", report)
    elif args.apply_promotion:
        if promotion_preflight_error:
            raise promotion_preflight_error
        manifest, public_targets = load_promotion_manifest(ROOT, stage, args.topic, args.date, args.run_id)
        apply_manifest_targets(ROOT, stage, public_targets, args.backup_dest)
        report["status"] = "promoted"
        report["promotion_manifest"] = manifest["manifest_path"]
        report["promotion_manifest_sha256"] = manifest["manifest_sha256"]
        write_json(stage / "report.json", report)
    elif args.promote:
        if promotion_preflight_error:
            raise promotion_preflight_error
        adapter_targets = adapter.build(ROOT, stage, args.date)
        public_targets = prepare_public_candidate_bundle(
            ROOT, args.topic, args.date, stage, report, adapter_targets, adapter
        )
        apply_manifest_targets(ROOT, stage, public_targets, args.backup_dest)
        report["status"] = "promoted"
        write_json(stage / "report.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
