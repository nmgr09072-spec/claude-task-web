"""課金・お金関連タスクを検出してユーザー承認待ちにする。"""

import logging

logger = logging.getLogger(__name__)

BILLING_KEYWORDS = [
    "課金", "決済", "支払", "クレジットカード", "請求", "料金変更",
    "プラン変更", "サブスクリプション", "stripe", "billing", "payment",
    "subscription", "upgrade", "downgrade", "有料", "月額変更",
    "API料金", "コスト変更", "予算", "費用", "価格変更",
]


def check_billing(task_title: str, task_description: str) -> bool:
    """課金・お金関連キーワードが含まれていたら True を返す。"""
    text = (task_title + " " + task_description).lower()
    for kw in BILLING_KEYWORDS:
        if kw.lower() in text:
            logger.warning("課金キーワード検出: '%s'", kw)
            return True
    return False


def create_approval_request(task, reason: str) -> None:
    """ApprovalRequestを作成してタスクを承認待ちにする。"""
    import django
    from tasks.models import ApprovalRequest, Status
    task.status = Status.WAITING_APPROVAL
    task.save()
    ApprovalRequest.objects.get_or_create(
        task=task,
        defaults={"reason": reason},
    )
    logger.info("承認待ちに設定: %s", task.title)
