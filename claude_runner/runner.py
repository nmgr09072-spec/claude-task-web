"""
Claude自律タスク実行スクリプト。
優先度順に未着手・承認済みタスクを1件取得し、claude -p で実行してアーカイブに記録する。
"""
import json
import logging
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = BASE_DIR / "config.json"
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "task_config.settings")

import django
django.setup()

from tasks.models import Task, CompletedTask, Status

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOG_DIR / "runner.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)


def load_config() -> dict:
    with open(CONFIG_FILE, encoding="utf-8") as f:
        return json.load(f)


def audit_log(event: str, detail: str = "") -> None:
    """全実行イベントを監査ログに記録する。"""
    log_file = BASE_DIR / load_config()["safety"]["audit_log"]
    log_file.parent.mkdir(exist_ok=True)
    with open(log_file, "a", encoding="utf-8") as f:
        from datetime import datetime
        f.write(f"{datetime.now().isoformat()} | {event} | {detail}\n")


def check_daily_limit(config: dict) -> bool:
    """本日の実行回数が上限に達していないか確認する。"""
    max_runs = config["execution"].get("max_runs_per_day", 3)
    log_file = BASE_DIR / config["safety"]["audit_log"]
    if not log_file.exists():
        return True
    today_str = date.today().isoformat()
    runs_today = sum(
        1 for line in log_file.read_text(encoding="utf-8").splitlines()
        if line.startswith(today_str) and "TASK_START" in line
    )
    if runs_today >= max_runs:
        logger.warning(f"本日の実行上限({max_runs}回)に達しました。実行をスキップします。")
        audit_log("DAILY_LIMIT_REACHED", f"runs_today={runs_today}")
        return False
    return True


def safety_check(task: Task, config: dict) -> tuple[bool, str]:
    """タスク内容が禁止事項に触れていないか確認する。"""
    safety = config.get("safety", {})
    forbidden_keywords = safety.get("forbidden_keywords", [])
    forbidden_paths = safety.get("forbidden_paths", [])
    require_approval = safety.get("require_approval_for_claude_tasks", True)

    text = f"{task.title} {task.description}".lower()

    for kw in forbidden_keywords:
        if kw.lower() in text:
            return False, f"禁止キーワード検出: '{kw}'"

    for path in forbidden_paths:
        if path.lower() in text:
            return False, f"禁止パス検出: '{path}'"

    if require_approval and task.created_by == "claude" and not task.approved:
        return False, "Claudeが生成したタスクは未承認です。管理画面から承認してください。"

    return True, "OK"


def get_top_task(config: dict) -> Task | None:
    """優先度順に実行可能なタスクを取得する。"""
    require_approval = config["safety"].get("require_approval_for_claude_tasks", True)
    qs = Task.objects.filter(status=Status.PENDING)
    if require_approval:
        qs = qs.filter(approved=True)
    return qs.first()


def execute_task(task: Task, config: dict) -> str:
    """claude -p でタスクを実行して出力を返す。"""
    project_dir = config["execution"]["project_dir"]
    claude_cmd = config["execution"]["claude_command"]
    timeout = config["execution"]["timeout_minutes"] * 60
    dry_run = config["safety"].get("dry_run", False)

    prompt = task.title
    if task.description:
        prompt += f"\n\n詳細: {task.description}"

    if dry_run:
        logger.info(f"[DRY-RUN] 実行予定タスク: {task.title}")
        audit_log("DRY_RUN", task.title)
        return f"[DRY-RUN] 実行予定: {task.title}"

    logger.info(f"タスク実行開始: [{task.pk}] {task.title}")
    audit_log("TASK_START", f"id={task.pk} title={task.title}")
    task.status = Status.IN_PROGRESS
    task.save()

    try:
        result = subprocess.run(
            [claude_cmd, "-p", prompt],
            cwd=project_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = result.stdout + result.stderr
        logger.info(f"タスク実行完了: [{task.pk}] 終了コード={result.returncode}")
        audit_log("TASK_DONE", f"id={task.pk} returncode={result.returncode}")
        return output
    except subprocess.TimeoutExpired:
        msg = f"タイムアウト（{config['execution']['timeout_minutes']}分超過）"
        logger.error(f"タスクがタイムアウト: [{task.pk}]")
        audit_log("TASK_TIMEOUT", f"id={task.pk}")
        task.status = Status.PENDING
        task.save()
        return msg
    except FileNotFoundError:
        msg = "エラー: claude コマンドが見つかりません"
        logger.error(msg)
        audit_log("ERROR", msg)
        task.status = Status.PENDING
        task.save()
        return msg


def archive_task(task: Task, notes: str) -> None:
    """タスクを完了済みに変更（削除しない）。"""
    if notes:
        task.description = (task.description + f"\n\n[実行結果] {notes[:2000]}") if task.description else f"[実行結果] {notes[:2000]}"
    task.status = Status.DONE
    task.save()
    logger.info(f"タスクを完了済みに変更: {task.title}")


def _is_failed(output: str) -> bool:
    """実行出力からエラー・失敗を判定する。"""
    lower = output.lower()
    return any(kw in lower for kw in [
        "エラー", "失敗", "not found", "error", "exception", "traceback",
        "コマンドが見つかりません", "permission denied",
    ])


def run():
    import time
    from claude_runner.codex_fallback import CodexFallback
    from claude_runner.pdca import PDCAAnalyzer
    from claude_runner.billing_guard import check_billing, create_approval_request
    from claude_runner.task_generator import ensure_min_tasks, generate_tasks

    config = load_config()

    if not config["schedule"].get("enabled", True):
        logger.info("スケジュール実行が無効です")
        return

    if not check_daily_limit(config):
        return

    task = get_top_task(config)
    if not task:
        logger.info("実行可能なタスクがありません。タスク生成を試みます。")
        generate_tasks()
        return

    # 課金チェック（最優先）
    if check_billing(task.title, task.description):
        logger.warning("課金関連タスク検出 → 承認待ちに変更: %s", task.title)
        create_approval_request(task, "課金・お金関連の変更が含まれるため、PMの承認が必要です")
        audit_log("BILLING_GUARD", f"id={task.pk} title={task.title}")
        return

    ok, reason = safety_check(task, config)
    if not ok:
        logger.warning("安全チェックNG: %s → スキップ", reason)
        audit_log("SAFETY_BLOCK", f"id={task.pk} reason={reason}")
        task.status = Status.PENDING
        task.save()
        return

    # できるまで回し続けるループ
    max_retries = config["execution"].get("max_retries_per_task", 5)
    codex = CodexFallback()
    analyzer = PDCAAnalyzer()

    for attempt in range(1, max_retries + 1):
        logger.info("=" * 60)
        logger.info("【試行 %d/%d】%s", attempt, max_retries, task.title)
        audit_log("ATTEMPT_START", f"id={task.pk} attempt={attempt}/{max_retries}")

        # Step1: Claude実行
        claude_output = execute_task(task, config)
        if not _is_failed(claude_output):
            archive_task(task, claude_output)
            logger.info("✅ Claude成功（%d回目）: %s", attempt, task.title)
            audit_log("SUCCESS_CLAUDE", f"id={task.pk} attempt={attempt}")
            ensure_min_tasks(config)
            return

        logger.warning("Claude失敗（%d回目）→ Codex試行", attempt)

        # Step2: Codexフォールバック
        codex_error = claude_output
        try:
            codex_result = codex.execute(task.title, task.description, claude_output)
            if codex_result.success and not _is_failed(codex_result.output):
                archive_task(task, f"[Codex実行・{attempt}回目]\n{codex_result.output}")
                logger.info("✅ Codex成功（%d回目）: %s", attempt, task.title)
                audit_log("SUCCESS_CODEX", f"id={task.pk} attempt={attempt}")
                ensure_min_tasks(config)
                return
            codex_error = codex_result.error or codex_result.output
            logger.warning("Codexも失敗（%d回目）", attempt)
        except Exception as e:
            codex_error = str(e)
            logger.error("Codex例外: %s", e)

        # 最終試行なら諦めて保留
        if attempt >= max_retries:
            logger.error("❌ 最大試行%d回到達。保留します: %s", max_retries, task.title)
            audit_log("MAX_RETRIES_REACHED", f"id={task.pk}")
            task.description = (
                (task.description + "\n\n") if task.description else ""
            ) + f"[⚠️ {max_retries}回試行しても解決できませんでした。手動確認が必要です]"
            task.status = Status.PENDING
            task.save()
            break

        # Step3: PDCA改善 → 即時再試行
        logger.info("PDCA分析・改善中（%d回目失敗）→ 改善後に即再試行します", attempt)
        audit_log("PDCA_START", f"id={task.pk} attempt={attempt}")
        try:
            pdca_result = analyzer.analyze(
                task.title, task.description, claude_output, codex_error
            )
            analyzer.apply_improvements(pdca_result)

            # タスク説明にPDCA結果を追記（次の試行のヒントにする）
            pdca_note = (
                f"\n\n[PDCA試行{attempt}回目]\n"
                f"原因: {pdca_result.root_cause}\n"
                f"改善スキル: {pdca_result.missing_skill}\n"
                f"対応: {pdca_result.action_taken}"
            )
            task.description = (task.description or "") + pdca_note
            task.status = Status.IN_PROGRESS
            task.save()
            audit_log("PDCA_DONE", f"id={task.pk} attempt={attempt} agent={pdca_result.target_agent}")
            logger.info("PDCA改善完了（agent: %s）。5秒後に再試行...", pdca_result.target_agent)
            time.sleep(5)
        except Exception as e:
            logger.error("PDCA分析失敗: %s", e)
            time.sleep(3)

    ensure_min_tasks(config)


if __name__ == "__main__":
    run()
