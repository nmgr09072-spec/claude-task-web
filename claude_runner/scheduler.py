"""
cronスケジューラー設定スクリプト。
config.json の schedule.time を読んで crontab を自動更新する。

使い方:
  python scheduler.py install   # cronに登録
  python scheduler.py remove    # cronから削除
  python scheduler.py status    # 現在の登録状況を表示
  python scheduler.py set 09:00 # 実行時刻を変更してcronを更新
"""
import json
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = BASE_DIR / "config.json"
RUNNER_SCRIPT = BASE_DIR / "claude_runner" / "runner.py"
PYTHON = sys.executable
CRON_MARKER = "# task_web_claude_runner"


def load_config() -> dict:
    with open(CONFIG_FILE, encoding="utf-8") as f:
        return json.load(f)


def save_config(config: dict) -> None:
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def get_crontab() -> str:
    result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else ""


def set_crontab(content: str) -> None:
    proc = subprocess.run(["crontab", "-"], input=content, text=True)
    if proc.returncode != 0:
        print("crontab の設定に失敗しました。")
        sys.exit(1)


def build_cron_line(time_str: str) -> str:
    hour, minute = time_str.split(":")
    return f"{minute} {hour} * * * {PYTHON} {RUNNER_SCRIPT} {CRON_MARKER}"


def install(time_str: str | None = None) -> None:
    config = load_config()
    time_str = time_str or config["schedule"]["time"]
    crontab = get_crontab()

    lines = [l for l in crontab.splitlines() if CRON_MARKER not in l]
    lines.append(build_cron_line(time_str))
    set_crontab("\n".join(lines) + "\n")
    print(f"✅ cron登録完了: 毎日 {time_str} に実行します")


def remove() -> None:
    crontab = get_crontab()
    lines = [l for l in crontab.splitlines() if CRON_MARKER not in l]
    set_crontab("\n".join(lines) + "\n")
    print("🗑️  cronから削除しました")


def status() -> None:
    crontab = get_crontab()
    lines = [l for l in crontab.splitlines() if CRON_MARKER in l]
    if lines:
        print(f"✅ 登録済み: {lines[0]}")
    else:
        print("❌ 未登録")


def set_time(time_str: str) -> None:
    config = load_config()
    config["schedule"]["time"] = time_str
    save_config(config)
    install(time_str)
    print(f"✅ 実行時刻を {time_str} に変更してcronを更新しました")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)

    cmd = sys.argv[1]
    if cmd == "install":
        install()
    elif cmd == "remove":
        remove()
    elif cmd == "status":
        status()
    elif cmd == "set" and len(sys.argv) == 3:
        set_time(sys.argv[2])
    else:
        print(__doc__)
