from django.db import models
from django.utils import timezone


class Priority(models.TextChoices):
    HIGH = "high", "高"
    MEDIUM = "medium", "中"
    LOW = "low", "低"


class Status(models.TextChoices):
    PENDING = "pending", "未着手"
    IN_PROGRESS = "in_progress", "実行中"
    DONE = "done", "完了"
    WAITING_APPROVAL = "waiting_approval", "承認待ち"


class CreatedBy(models.TextChoices):
    USER = "user", "PM"
    CLAUDE = "claude", "Claude"


class Task(models.Model):
    title = models.CharField(max_length=200, verbose_name="タスク名")
    description = models.TextField(blank=True, verbose_name="詳細")
    priority = models.CharField(
        max_length=10, choices=Priority.choices, default=Priority.MEDIUM, verbose_name="優先度"
    )
    category = models.CharField(max_length=50, blank=True, verbose_name="カテゴリ")
    deadline = models.DateField(null=True, blank=True, verbose_name="締め切り")
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING, verbose_name="状態"
    )
    created_by = models.CharField(
        max_length=10, choices=CreatedBy.choices, default=CreatedBy.USER, verbose_name="作成者"
    )
    approved = models.BooleanField(
        default=True, verbose_name="承認済み",
        help_text="Claudeが生成したタスクはFalse。PMが承認するとTrueになり実行対象になる。"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="作成日時")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新日時")

    class Meta:
        ordering = [
            models.Case(
                models.When(priority="high", then=0),
                models.When(priority="medium", then=1),
                models.When(priority="low", then=2),
                default=3,
            ),
            "deadline",
            "created_at",
        ]
        verbose_name = "タスク"
        verbose_name_plural = "タスク一覧"

    def __str__(self):
        return self.title

    @property
    def is_overdue(self):
        if self.deadline and self.status != Status.DONE:
            return self.deadline < timezone.now().date()
        return False

    @property
    def is_today(self):
        if self.deadline:
            return self.deadline == timezone.now().date()
        return False


class CompletedTask(models.Model):
    task_title = models.CharField(max_length=200, verbose_name="タスク名")
    task_description = models.TextField(blank=True, verbose_name="タスク詳細")
    category = models.CharField(max_length=50, blank=True, verbose_name="カテゴリ")
    priority = models.CharField(max_length=10, choices=Priority.choices, verbose_name="優先度")
    completion_notes = models.TextField(blank=True, verbose_name="完了ノート（何をしたか）")
    completed_by = models.CharField(
        max_length=10, choices=CreatedBy.choices, default=CreatedBy.USER, verbose_name="完了者"
    )
    created_by = models.CharField(
        max_length=10, choices=CreatedBy.choices, default=CreatedBy.USER, verbose_name="作成者"
    )
    completed_at = models.DateTimeField(auto_now_add=True, verbose_name="完了日時")

    class Meta:
        ordering = ["-completed_at"]
        verbose_name = "完了済みタスク"
        verbose_name_plural = "完了済みタスク"

    def __str__(self):
        return f"[完了] {self.task_title}"


class ApprovalRequest(models.Model):
    """ユーザー承認が必要なタスク（課金関連など）。"""
    task = models.OneToOneField(Task, on_delete=models.CASCADE, related_name="approval_request")
    reason = models.TextField(verbose_name="承認が必要な理由")
    created_at = models.DateTimeField(auto_now_add=True)
    approved = models.BooleanField(null=True, default=None, verbose_name="承認状態")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "承認待ちタスク"
        verbose_name_plural = "承認待ちタスク"

    def __str__(self) -> str:
        return f"[承認待ち] {self.task.title}"


class Config(models.Model):
    key = models.CharField(max_length=100, unique=True, verbose_name="設定キー")
    value = models.TextField(verbose_name="値")
    description = models.CharField(max_length=200, blank=True, verbose_name="説明")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "設定"
        verbose_name_plural = "システム設定"

    def __str__(self):
        return f"{self.key} = {self.value}"
