"""Claudeが失敗したタスクを codex exec CLI で実行するフォールバック。"""

import logging
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

CODEX_CMD = "codex"
PROJECT_DIR = Path("/Users/motoki/claude会社/claude全自動")
TIMEOUT_SEC = 300


@dataclass
class CodexResult:
    success: bool
    output: str
    error: str | None = None


class CodexFallback:
    def __init__(self) -> None:
        from dotenv import load_dotenv
        load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")

    def execute(self, task_title: str, task_description: str, claude_error: str) -> CodexResult:
        """codex exec CLI でタスクを実行する。失敗時はOpenAI APIにフォールバック。"""
        prompt = (
            f"タスク: {task_title}\n"
            f"詳細: {task_description or '(なし)'}\n\n"
            f"※ Claudeが以下のエラーで失敗しました。同じ失敗を避けてください:\n"
            f"{claude_error}\n\n"
            "このタスクを実装して、何をしたかを日本語で報告してください。"
        )

        # --- Step 1: codex exec CLI ---
        result = self._run_codex_exec(prompt)
        if result is not None:
            return result

        # --- Step 2: OpenAI API フォールバック ---
        logger.warning("codex exec が使えません。OpenAI APIにフォールバックします。")
        return self._run_api(prompt)

    def _run_codex_exec(self, prompt: str) -> CodexResult | None:
        """codex exec CLI を subprocess で実行する。CLI が使えない場合は None を返す。"""
        import shutil
        if not shutil.which(CODEX_CMD):
            logger.warning("codex コマンドが見つかりません")
            return None

        out_file = tempfile.NamedTemporaryFile(suffix=".txt", delete=False)
        out_path = out_file.name
        out_file.close()

        try:
            proc = subprocess.run(
                [
                    CODEX_CMD, "exec",
                    "--dangerously-bypass-approvals-and-sandbox",
                    "-C", str(PROJECT_DIR),
                    "-o", out_path,
                    prompt,
                ],
                cwd=str(PROJECT_DIR),
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SEC,
                env={**os.environ},
            )
            output = Path(out_path).read_text(encoding="utf-8") if Path(out_path).exists() else proc.stdout
            success = proc.returncode == 0 and bool(output.strip())
            logger.info("codex exec 完了 (exit=%d, %d chars)", proc.returncode, len(output))
            return CodexResult(success=success, output=output, error=proc.stderr if not success else None)
        except subprocess.TimeoutExpired:
            logger.error("codex exec タイムアウト (%ds)", TIMEOUT_SEC)
            return CodexResult(success=False, output="", error=f"タイムアウト（{TIMEOUT_SEC}秒）")
        except Exception as e:
            logger.error("codex exec 例外: %s", e)
            return None
        finally:
            if Path(out_path).exists():
                Path(out_path).unlink(missing_ok=True)

    def _run_api(self, prompt: str) -> CodexResult:
        """OpenAI Chat Completions API でフォールバック実行する。"""
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            return CodexResult(success=False, output="", error="OPENAI_API_KEY が未設定です")
        try:
            from openai import OpenAI
            client = OpenAI(api_key=api_key)
            response = client.chat.completions.create(
                model=os.environ.get("OPENAI_MODEL", "gpt-4o"),
                messages=[
                    {"role": "system", "content": "あなたはAI開発チームの実装エージェントです。指示されたタスクを実行し、結果を報告してください。"},
                    {"role": "user", "content": prompt},
                ],
            )
            output = response.choices[0].message.content or ""
            logger.info("OpenAI API フォールバック成功")
            return CodexResult(success=True, output=output)
        except Exception as e:
            logger.error("OpenAI API フォールバック失敗: %s", e)
            return CodexResult(success=False, output="", error=str(e))
