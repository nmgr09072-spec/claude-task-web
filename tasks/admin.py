from django.contrib import admin
from .models import Task, CompletedTask, Config


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ["title", "priority", "category", "deadline", "status", "created_by", "approved", "created_at"]
    list_filter = ["priority", "status", "category", "created_by", "approved"]
    search_fields = ["title", "description"]
    list_editable = ["priority", "status", "approved"]


@admin.register(CompletedTask)
class CompletedTaskAdmin(admin.ModelAdmin):
    list_display = ["task_title", "priority", "category", "completed_by", "completed_at"]
    list_filter = ["priority", "category", "completed_by"]
    search_fields = ["task_title", "completion_notes"]
    readonly_fields = ["completed_at"]


@admin.register(Config)
class ConfigAdmin(admin.ModelAdmin):
    list_display = ["key", "value", "description", "updated_at"]
    search_fields = ["key", "description"]
