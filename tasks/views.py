import logging
from django.shortcuts import render, get_object_or_404, redirect
from django.utils import timezone
from django.db.models import Q
from .models import Task, CompletedTask, Status, Priority, ApprovalRequest
from .forms import TaskForm

logger = logging.getLogger(__name__)


def index(request):
    """メイン画面：今日のタスク + 全未完了タスク一覧"""
    today = timezone.now().date()

    if request.method == "POST":
        form = TaskForm(request.POST)
        if form.is_valid():
            form.save()
            logger.info(f"タスク追加: {form.cleaned_data['title']}")
            return redirect("index")
    else:
        form = TaskForm()

    pending_tasks = Task.objects.filter(status__in=[Status.PENDING, Status.IN_PROGRESS])
    today_tasks = pending_tasks.filter(deadline=today)
    overdue_tasks = pending_tasks.filter(deadline__lt=today)
    other_tasks = pending_tasks.filter(Q(deadline__gt=today) | Q(deadline__isnull=True))

    category = request.GET.get("category", "")
    if category:
        pending_tasks = pending_tasks.filter(category=category)
        today_tasks = today_tasks.filter(category=category)

    categories = Task.objects.values_list("category", flat=True).exclude(category="").distinct()

    return render(request, "tasks/index.html", {
        "form": form,
        "today_tasks": today_tasks,
        "overdue_tasks": overdue_tasks,
        "other_tasks": other_tasks,
        "categories": categories,
        "selected_category": category,
        "today": today,
        "pending_count": pending_tasks.count(),
    })


def _extract_summary(description: str) -> tuple[str, str]:
    """説明文からサマリーと技術ログを分離する。サマリーは本来の目的、ログは[xxx]以降。"""
    import re
    if not description:
        return "", ""
    # [実行結果][完了メモ][PDCA など技術ログの前までをサマリーとする
    match = re.search(r'\n\n\[(?:実行結果|完了メモ|PDCA|Codex|⚠️)', description)
    if match:
        return description[:match.start()].strip(), description[match.start():].strip()
    return description.strip(), ""


def archive(request):
    """完了済みタスク一覧（Task.status=done + 旧CompletedTask）"""
    category = request.GET.get("category", "")
    completed_by = request.GET.get("completed_by", "")

    done_tasks = Task.objects.filter(status=Status.DONE)
    if category:
        done_tasks = done_tasks.filter(category=category)

    # サマリーと技術ログを分離して渡す
    done_tasks_with_summary = []
    for task in done_tasks:
        summary, tech_log = _extract_summary(task.description)
        done_tasks_with_summary.append({
            "task": task,
            "summary": summary,
            "tech_log": tech_log,
        })

    legacy_tasks = CompletedTask.objects.all()
    if category:
        legacy_tasks = legacy_tasks.filter(category=category)
    if completed_by:
        legacy_tasks = legacy_tasks.filter(completed_by=completed_by)

    categories = sorted(set(
        list(Task.objects.filter(status=Status.DONE).values_list("category", flat=True).exclude(category="").distinct()) +
        list(CompletedTask.objects.values_list("category", flat=True).exclude(category="").distinct())
    ))

    total_done = done_tasks.count() + legacy_tasks.count()
    claude_done = done_tasks.filter(created_by="claude").count() + legacy_tasks.filter(completed_by="claude").count()

    return render(request, "tasks/archive.html", {
        "done_tasks_with_summary": done_tasks_with_summary,
        "legacy_tasks": legacy_tasks,
        "categories": categories,
        "selected_category": category,
        "selected_completed_by": completed_by,
        "total_done": total_done,
        "claude_done": claude_done,
    })


def complete_task(request, pk):
    """タスクを完了済みに変更（削除しない）"""
    if request.method != "POST":
        return redirect("index")

    task = get_object_or_404(Task, pk=pk)
    notes = request.POST.get("notes", "")
    if notes:
        task.description = (task.description + f"\n\n[完了メモ] {notes}") if task.description else f"[完了メモ] {notes}"
    task.status = Status.DONE
    task.save()
    logger.info(f"タスク完了: {task.title}")
    return redirect("index")


def restore_task(request, pk):
    """完了済みTask → 未着手に戻す"""
    if request.method != "POST":
        return redirect("archive")

    task = get_object_or_404(Task, pk=pk)
    task.status = Status.PENDING
    task.save()
    logger.info(f"タスクを未着手に戻す: {task.title}")
    return redirect("archive")


def restore_legacy_task(request, pk):
    """旧CompletedTask → 新規Task（未着手）として復元"""
    if request.method != "POST":
        return redirect("archive")

    completed = get_object_or_404(CompletedTask, pk=pk)
    Task.objects.create(
        title=completed.task_title,
        description=completed.completion_notes or completed.task_description,
        category=completed.category,
        priority=completed.priority,
        created_by=completed.created_by,
        status=Status.PENDING,
    )
    completed.delete()
    logger.info(f"旧完了タスクを未着手に復元: {completed.task_title}")
    return redirect("archive")


def change_status(request, pk):
    """タスクのステータスを変更（未着手 ↔ 実行中）"""
    if request.method != "POST":
        return redirect("index")

    task = get_object_or_404(Task, pk=pk)
    new_status = request.POST.get("status")
    if new_status in [Status.PENDING, Status.IN_PROGRESS, Status.DONE]:
        task.status = new_status
        task.save()
        logger.info(f"ステータス変更: {task.title} → {new_status}")
    return redirect("index")


def delete_task(request, pk):
    """タスクを削除"""
    if request.method != "POST":
        return redirect("index")

    task = get_object_or_404(Task, pk=pk)
    logger.info(f"タスク削除: {task.title}")
    task.delete()
    return redirect("index")


def edit_task(request, pk):
    """タスクを編集"""
    task = get_object_or_404(Task, pk=pk)

    if request.method == "POST":
        form = TaskForm(request.POST, instance=task)
        if form.is_valid():
            form.save()
            return redirect("index")
    else:
        form = TaskForm(instance=task)

    return render(request, "tasks/edit.html", {"form": form, "task": task})


def approval_list(request):
    """承認待ちタスク一覧"""
    approval_requests = ApprovalRequest.objects.filter(approved__isnull=True).select_related("task")
    return render(request, "tasks/approval.html", {"approval_requests": approval_requests})


def approve_task(request, pk):
    """タスクを承認 → 未着手に戻して実行待ちにする"""
    if request.method != "POST":
        return redirect("approval_list")
    ar = get_object_or_404(ApprovalRequest, pk=pk)
    ar.approved = True
    ar.save()
    ar.task.status = Status.PENDING
    ar.task.save()
    logger.info("タスク承認: %s", ar.task.title)
    return redirect("approval_list")


def reject_task(request, pk):
    """タスクを拒否 → タスク削除"""
    if request.method != "POST":
        return redirect("approval_list")
    ar = get_object_or_404(ApprovalRequest, pk=pk)
    title = ar.task.title
    ar.task.delete()
    logger.info("タスク拒否・削除: %s", title)
    return redirect("approval_list")
