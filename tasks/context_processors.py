from django.utils import timezone
from .models import ApprovalRequest, Task, Status


def nav_badges(request):
    today = timezone.now().date()
    return {
        "approval_badge": ApprovalRequest.objects.filter(approved__isnull=True).count(),
        "archive_badge": Task.objects.filter(status=Status.DONE, updated_at__date=today).count(),
    }
