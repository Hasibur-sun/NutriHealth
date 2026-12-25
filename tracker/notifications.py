from django.urls import reverse
from django.utils import timezone

from .models import Notification
from .nutrition import get_day_summary

# Functions for the notifications of the users. The views call the first two.


# Save one notification for a user.
def add_notification(user, text, link):
    Notification.objects.create(user=user, text=text, link=link)


# Tell the user if today's meals are over the calorie limit, only once per day.
def check_calorie_limit(user):
    summary = get_day_summary(user, timezone.localdate())
    if summary["over"] == 0:
        return
    # Only this kind of notification links to the overview, so the link shows
    # if the user was already told today.
    link = reverse("overview")
    already_told = Notification.objects.filter(
        user=user, link=link, created_at__date=timezone.localdate()
    ).exists()
    if not already_told:
        limit = summary["targets"]["calories"]
        add_notification(user, f"You went over your calorie limit of {limit:,} kcal.", link)


# Give every user page its notifications. This is a "context processor": Django
# runs it for each page (see settings.py), so the views do not have to repeat it.
def notifications(request):
    if not request.user.is_authenticated or request.user.role != "user":
        return {}
    all_notifications = Notification.objects.filter(user=request.user)
    return {
        "notifications": all_notifications.order_by("-id")[:5],
        "unread_notifications": all_notifications.filter(is_read=False).count(),
    }
