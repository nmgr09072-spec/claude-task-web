"""Claude+CodexによるPDCA分析と自己成長。"""

import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

AGENTS_DIR = Path("/Users/motoki/claude会社/claude全自動/.claude/agents")
KNOWLEDGE_DIR = Path("/Users/motoki/claude会社/claude全自動/knowledge")


@dataclass
class PDCAResult:
    root_cause: str
    missing_skill: str
    target_agent: str
    improvement: str
    action_taken: str


class PDCAAnalyzer:
    def __init__(self) -> None:
        from dotenv import load_dotenv
        load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")
        from anthropic import Anthropic
        self.anthropic = Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

    def analyze(
        self,
        task_title: str,
        task_description: str,
        claude_error: str,
        codex_error: str,
    ) -> PDCAResult:
        """Claude+Codex両方が失敗した原因を分析し改善策を返す。"""
        prompt = f"""以下のタスクでClaudeとCodexの両方が失敗しました。PDCA分析を行い、JSON形式で回答してください。

タスク名: {task_title}
タスク詳細: {task_description}

Claudeのエラー:
{claude_error}

Codexのエラー:
{codex_error}

以下のJSON形式のみで回答してください（説明文不要）:
{{
  "root_cause": "失敗の根本原因（1〜2文）",
  "missing_skill": "不足していたスキルや知識",
  "target_agent": "強化すべきagentファイル名（例: developer, researcher, qa など）",
  "improvement": "該当agentのmdファイルに追記すべき具体的なスキル・注意事項（箇条書き可）",
  "action_taken": "今回実施した改善アクションの要約"
}}"""

        try:
            response = self.anthropic.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=1024,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text.strip()
            # JSON部分だけ抽出
            if "```" in text:
                text = text.split("```")[1].replace("json", "").strip()
            data = json.loads(text)
            logger.info("PDCA分析完了: agent=%s", data.get("target_agent"))
            return PDCAResult(**data)
        except Exception as e:
            logger.error("PDCA分析失敗: %s", e)
            return PDCAResult(
                root_cause="分析失敗: " + str(e),
                missing_skill="不明",
                target_agent="developer",
                improvement="エラー詳細を確認し手動で対処してください。",
                action_taken="PDCA分析自体が失敗しました。",
            )

    def apply_improvements(self, result: PDCAResult) -> None:
        """分析結果をagent mdファイル・知識ベースに反映する。"""
        self._update_agent_md(result)
        self._update_pm_brain(result)
        self._save_session(result)

    def _update_agent_md(self, result: PDCAResult) -> None:
        agent_file = AGENTS_DIR / f"{result.target_agent}.md"
        addition = f"\n\n## ⚠️ PDCA追加スキル（{datetime.now().strftime('%Y-%m-%d')}）\n{result.improvement}\n"

        if not agent_file.exists():
            # 新しい部署が必要と判断されたら自動作成
            logger.info("新しいagentファイルを作成: %s", agent_file.name)
            agent_file.write_text(
                f"# {result.target_agent} エージェント\n\n"
                f"PDCAにより自動生成された部署です。\n\n"
                f"**生成日**: {datetime.now().strftime('%Y-%m-%d')}\n"
                f"**生成理由**: {result.root_cause}\n"
                + addition,
                encoding="utf-8",
            )
            # CLAUDE.mdに新部署を通知する記録を残す
            self._notify_new_agent(result)
        else:
            with open(agent_file, "a", encoding="utf-8") as f:
                f.write(addition)
        logger.info("agentスキル更新: %s", agent_file.name)

    def _notify_new_agent(self, result: PDCAResult) -> None:
        """新部署作成をpm_brain.mdに記録する。"""
        pm_brain = KNOWLEDGE_DIR / "pm_brain.md"
        if not pm_brain.exists():
            return
        notice = (
            f"\n\n## 🆕 新部署追加（{datetime.now().strftime('%Y-%m-%d')}）\n"
            f"- 部署名: `{result.target_agent}`\n"
            f"- 作成理由: {result.root_cause}\n"
            f"- 担当スキル: {result.missing_skill}\n"
        )
        with open(pm_brain, "a", encoding="utf-8") as f:
            f.write(notice)
        logger.info("新部署をpm_brain.mdに通知")

    def _update_pm_brain(self, result: PDCAResult) -> None:
        pm_brain = KNOWLEDGE_DIR / "pm_brain.md"
        if not pm_brain.exists():
            return
        addition = (
            f"\n\n## PDCA学習記録（{datetime.now().strftime('%Y-%m-%d %H:%M')}）\n"
            f"- 原因: {result.root_cause}\n"
            f"- 不足スキル: {result.missing_skill}\n"
            f"- 対応agent: {result.target_agent}\n"
            f"- 改善内容: {result.improvement}\n"
        )
        with open(pm_brain, "a", encoding="utf-8") as f:
            f.write(addition)
        logger.info("pm_brain.md を更新")

    def _save_session(self, result: PDCAResult) -> None:
        sessions_dir = KNOWLEDGE_DIR / "sessions"
        sessions_dir.mkdir(exist_ok=True)
        session_file = sessions_dir / f"pdca_{datetime.now().strftime('%Y-%m-%d_%H%M%S')}.md"
        content = (
            f"# PDCA分析セッション\n\n"
            f"**日時**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
            f"**根本原因**: {result.root_cause}\n\n"
            f"**不足スキル**: {result.missing_skill}\n\n"
            f"**対象agent**: {result.target_agent}\n\n"
            f"**追加スキル**:\n{result.improvement}\n\n"
            f"**実施アクション**: {result.action_taken}\n"
        )
        session_file.write_text(content, encoding="utf-8")
        logger.info("PDCAセッション保存: %s", session_file.name)
