from django.urls import path
from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("archive/", views.archive, name="archive"),
    path("complete/<int:pk>/", views.complete_task, name="complete_task"),
    path("restore/<int:pk>/", views.restore_task, name="restore_task"),
    path("restore/legacy/<int:pk>/", views.restore_legacy_task, name="restore_legacy_task"),
    path("status/<int:pk>/", views.change_status, name="change_status"),
    path("delete/<int:pk>/", views.delete_task, name="delete_task"),
    path("edit/<int:pk>/", views.edit_task, name="edit_task"),
    path("approvals/", views.approval_list, name="approval_list"),
    path("approve/<int:pk>/", views.approve_task, name="approve_task"),
    path("reject/<int:pk>/", views.reject_task, name="reject_task"),
]
