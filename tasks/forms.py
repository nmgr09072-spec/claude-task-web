from django import forms
from .models import Task


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "description", "priority", "category", "deadline"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "タスク名を入力", "class": "form-input"}),
            "description": forms.Textarea(attrs={"rows": 3, "placeholder": "詳細（任意）", "class": "form-input"}),
            "priority": forms.Select(attrs={"class": "form-select"}),
            "category": forms.TextInput(attrs={"placeholder": "例：開発・勉強・仕事", "class": "form-input"}),
            "deadline": forms.DateInput(attrs={"type": "date", "class": "form-input"}),
        }
