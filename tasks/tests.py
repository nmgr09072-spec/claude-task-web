from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from .models import Task, CompletedTask, Priority, Status


class TaskModelTest(TestCase):
    def test_create_task(self):
        task = Task.objects.create(title="テストタスク", priority=Priority.HIGH)
        self.assertEqual(task.title, "テストタスク")
        self.assertEqual(task.status, Status.PENDING)

    def test_is_overdue(self):
        yesterday = timezone.now().date() - timezone.timedelta(days=1)
        task = Task.objects.create(title="期限切れ", deadline=yesterday)
        self.assertTrue(task.is_overdue)

    def test_is_today(self):
        today = timezone.now().date()
        task = Task.objects.create(title="今日のタスク", deadline=today)
        self.assertTrue(task.is_today)

    def test_priority_ordering(self):
        Task.objects.create(title="低", priority=Priority.LOW)
        Task.objects.create(title="高", priority=Priority.HIGH)
        Task.objects.create(title="中", priority=Priority.MEDIUM)
        tasks = list(Task.objects.all())
        self.assertEqual(tasks[0].priority, Priority.HIGH)
        self.assertEqual(tasks[1].priority, Priority.MEDIUM)
        self.assertEqual(tasks[2].priority, Priority.LOW)


class TaskViewTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.task = Task.objects.create(title="テストタスク", priority=Priority.HIGH)

    def test_index_get(self):
        res = self.client.get(reverse("index"))
        self.assertEqual(res.status_code, 200)

    def test_add_task(self):
        res = self.client.post(reverse("index"), {"title": "新タスク", "priority": "medium"})
        self.assertEqual(res.status_code, 302)
        self.assertTrue(Task.objects.filter(title="新タスク").exists())

    def test_complete_task(self):
        res = self.client.post(reverse("complete_task", args=[self.task.pk]), {"notes": "完了しました"})
        self.assertEqual(res.status_code, 302)
        self.assertFalse(Task.objects.filter(pk=self.task.pk).exists())
        self.assertTrue(CompletedTask.objects.filter(task_title="テストタスク").exists())

    def test_delete_task(self):
        res = self.client.post(reverse("delete_task", args=[self.task.pk]))
        self.assertEqual(res.status_code, 302)
        self.assertFalse(Task.objects.filter(pk=self.task.pk).exists())

    def test_delete_get_rejected(self):
        res = self.client.get(reverse("delete_task", args=[self.task.pk]))
        self.assertEqual(res.status_code, 302)
        self.assertTrue(Task.objects.filter(pk=self.task.pk).exists())

    def test_archive_view(self):
        CompletedTask.objects.create(task_title="完了済み", priority=Priority.MEDIUM, completed_by="user", created_by="user")
        res = self.client.get(reverse("archive"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "完了済み")
