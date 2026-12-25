from datetime import timedelta

from django.utils import timezone

from .models import MealItem, User

# Functions for the reports on the admin page.

PERIOD_DAYS = {"week": 7, "month": 30}


# Return the calories of each day on which the user logged a meal.
def get_logged_days(user, days):
    today = timezone.localdate()
    items = MealItem.objects.filter(
        meal__user=user,
        meal__eaten_at__date__range=(today - timedelta(days=days - 1), today),
    )
    calories = {}
    for item in items.select_related("food", "meal"):
        day = timezone.localdate(item.meal.eaten_at)
        calories[day] = calories.get(day, 0) + item.food.calories * item.servings
    return calories


# Return the regular or irregular users of one period.
# A regular user logged meals on at least half of the days.
def get_report(period, user_type):
    days = PERIOD_DAYS[period]
    rows = []
    for user in User.objects.filter(role="user", is_active=True).order_by("id"):
        calories = get_logged_days(user, days)
        is_regular = len(calories) >= days / 2
        if is_regular != (user_type == "regular"):
            continue
        average = None
        if calories:
            average = round(sum(calories.values()) / len(calories))
        rows.append({"user": user, "is_regular": is_regular, "average": average})
    return rows
