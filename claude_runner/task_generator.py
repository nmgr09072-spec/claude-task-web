"""
Claudeが自律的にタスクを生成する。
daily_reportのRoadmap・knowledge/sessionsを参照してタスクキューを補充する。
"""
import json
import logging
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BASE_DIR.parent.parent
CONFIG_FILE = BASE_DIR / "config.json"

logger = logging.getLogger(__name__)

ROADMAP_SOURCES = [
    PROJECT_DIR / "output" / "daily_report" / "README.md",
    PROJECT_DIR / "knowledge" / "improvements" / "log.md",
]
SESSION_DIR = PROJECT_DIR / "knowledge" / "sessions"


def load_config() -> dict:
    with open(CONFIG_FILE, encoding="utf-8") as f:
        return json.load(f)


def parse_roadmap_tasks() -> list[dict]:
    """README の Future Roadmap から未完了タスクを取得する。"""
    tasks = []
    for source in ROADMAP_SOURCES:
        if not source.exists():
            continue
        text = source.read_text(encoding="utf-8")
        for line in text.splitlines():
            match = re.match(r"\s*-\s*\[\s*\]\s*(.+)", line)
            if match:
                tasks.append({
                    "title": match.group(1).strip(),
                    "category": "開発",
                    "priority": "medium",
                    "source": str(source.name),
                })
    return tasks


def parse_session_improvements() -> list[dict]:
    """knowledge/sessions から改善点を取得する。"""
    tasks = []
    if not SESSION_DIR.exists():
        return tasks

    for session_file in sorted(SESSION_DIR.glob("*.md"), reverse=True)[:3]:
        text = session_file.read_text(encoding="utf-8")
        in_improvement = False
        for line in text.splitlines():
            if "改善" in line or "次回" in line:
                in_improvement = True
            if in_improvement and line.startswith("- "):
                item = line.lstrip("- ").strip()
                if len(item) > 5:
                    tasks.append({
                        "title": item,
                        "category": "システム改善",
                        "priority": "low",
                        "source": session_file.name,
                    })
    return tasks


def generate_tasks() -> int:
    """タスクを生成してDBに追加する。重複チェックあり。"""
    import os
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "task_config.settings")
    import django
    django.setup()
    from tasks.models import Task, CreatedBy

    config = load_config()
    max_gen = config["task_generation"]["max_generate_per_run"]
    sources = config["task_generation"]["sources"]

    candidates = []
    if "daily_report_roadmap" in sources:
        candidates.extend(parse_roadmap_tasks())
    if "knowledge_sessions" in sources:
        candidates.extend(parse_session_improvements())

    existing_titles = set(Task.objects.values_list("title", flat=True))
    added = 0

    for candidate in candidates:
        if added >= max_gen:
            break
        if candidate["title"] in existing_titles:
            continue
        Task.objects.create(
            title=candidate["title"],
            category=candidate.get("category", ""),
            priority=candidate.get("priority", "medium"),
            created_by=CreatedBy.CLAUDE,
            approved=False,
        )
        existing_titles.add(candidate["title"])
        added += 1
        logger.info(f"タスク自動生成: {candidate['title']} (ソース: {candidate.get('source', '?')})")

    logger.info(f"タスク生成完了: {added}件追加")
    return added


def ensure_min_tasks(config: dict | None = None) -> None:
    """最小タスク数を下回っていたら自動生成する。"""
    import os
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "task_config.settings")
    import django
    django.setup()
    from tasks.models import Task, Status

    if config is None:
        config = load_config()

    min_tasks = config["task_generation"]["min_pending_tasks"]
    current = Task.objects.filter(status=Status.PENDING).count()

    if current < min_tasks:
        logger.info(f"タスクが{current}件（最小{min_tasks}件）→ 自動生成します")
        generate_tasks()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    generate_tasks()
