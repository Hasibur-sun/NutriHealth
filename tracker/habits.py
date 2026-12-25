from datetime import timedelta
from math import ceil

from django.db.models import Sum

from .models import SleepEntry, WaterEntry, WeightEntry
from .nutrition import get_age, get_percent

# Functions that collect water, sleep and weight for one day. The views use them.

WATER_GOAL_ML = 2500


# Turn minutes into text, for example 440 into "7h 20m".
def format_minutes(minutes):
    return f"{minutes // 60}h {minutes % 60:02d}m"


# Return the last 7 days, ending with the given day.
def get_week(day):
    return [day - timedelta(days=days_ago) for days_ago in range(6, -1, -1)]


# Return how many ml of water the user drank on one day.
def get_water_total(user, day):
    entries = WaterEntry.objects.filter(user=user, drunk_at__date=day)
    return entries.aggregate(total=Sum("amount_ml"))["total"] or 0


# Collect the water of one day and of the last 7 days.
def get_water_summary(user, day):
    total = get_water_total(user, day)
    percent = get_percent(total, WATER_GOAL_ML)
    goal_met = [get_water_total(user, week_day) >= WATER_GOAL_ML for week_day in get_week(day)]
    return {
        "entries": WaterEntry.objects.filter(user=user, drunk_at__date=day).order_by("drunk_at"),
        "total": total,
        # :g removes zeros that are not needed, so 1.50 becomes 1.5.
        "litres": f"{total / 1000:g}",
        "goal": WATER_GOAL_ML,
        "goal_litres": f"{WATER_GOAL_ML / 1000:g}",
        "percent": percent,
        "bar_width": min(percent, 100),
        "remaining": max(WATER_GOAL_ML - total, 0),
        "week": goal_met,
        "week_count": sum(goal_met),
        "week_percent": get_percent(sum(goal_met), 7),
    }


# Compare one night with the goal.
def get_sleep_status(percent):
    if percent >= 100:
        return "Goal reached"
    if percent >= 90:
        return "On target"
    return "Below goal"


# Collect the sleep of one day and of the last 7 days.
def get_sleep_summary(user, day):
    goal_minutes = user.profile.sleep_goal_hours * 60
    entries = SleepEntry.objects.filter(user=user, date__range=(get_week(day)[0], day))
    nights = []
    for entry in entries.order_by("-date"):
        minutes = entry.get_minutes()
        percent = get_percent(minutes, goal_minutes)
        nights.append({
            "entry": entry,
            "minutes": minutes,
            "text": format_minutes(minutes),
            "percent": percent,
            "bar_width": min(percent, 100),
            # Compare the real minutes, because 99.6% would be rounded to 100%.
            "status": get_sleep_status(minutes / goal_minutes * 100),
        })

    average = 0
    if nights:
        average = round(sum(night["minutes"] for night in nights) / len(nights))
    average_percent = get_percent(average, goal_minutes)
    last_night = nights[0] if nights and nights[0]["entry"].date == day else None
    return {
        "goal_hours": user.profile.sleep_goal_hours,
        "last_night": last_night,
        "recent": nights[:4],
        "nights_tracked": len(nights),
        "average": format_minutes(average) if nights else "—",
        "average_percent": average_percent,
        "average_bar_width": min(average_percent, 100),
    }


# Place the weights of the last 7 days on the SVG chart (700 wide, 245 high).
# x is how far to the right a point is, and y is how far down it is.
# Example with the weights 61.0 and 60.0, where 60.0 is from the third day:
#   top = 61 and step = 1, so the lines show 61, 60 and 59.
#   61.0 is on the top line, so y = 30. 60.0 is one line lower, so y = 30 + 55 = 85.
#   The third day is two days after the first, so x = 68 + 98 * 2 = 264.
def get_weight_chart(entries, day):
    week = get_week(day)
    # The first day is at x = 68 and each next day is 98 further to the right.
    days = [{"date": week_day, "label_x": 48 + 98 * i} for i, week_day in enumerate(week)]
    entries = [entry for entry in entries if entry.date >= week[0]]
    if not entries:
        return {"days": days, "points": [], "axis": []}

    weights = [float(entry.weight_kg) for entry in entries]
    # The top line is a whole number. The lines are 55 apart, "step" kg each.
    top = ceil(max(weights))
    step = max(1, ceil((top - min(weights)) / 3))
    points = []
    # The newest entry is first in the list, but the line is drawn from left to right.
    for entry in reversed(entries):
        points.append({
            "x": 68 + 98 * week.index(entry.date),
            "y": round(30 + (top - float(entry.weight_kg)) / step * 55),
        })
    axis = [{"y": 34 + 55 * i, "weight": top - step * i} for i in range(3)]
    return {"days": days, "points": points, "axis": axis}


# Collect the latest weight up to one day, the change and the chart.
def get_weight_summary(user, day):
    # Newest entry first.
    entries = list(WeightEntry.objects.filter(user=user, date__lte=day).order_by("-date"))
    latest = entries[0] if entries else None
    previous = entries[1] if len(entries) > 1 else None
    change = "—"
    if previous:
        # +.1f always writes + or -. We use the longer minus sign of the design.
        change = f"{latest.weight_kg - previous.weight_kg:+.1f} kg".replace("-", "−")
    return {
        "latest": latest,
        "previous": previous,
        "change": change,
        "recent": entries[:3],
        "chart": get_weight_chart(entries, day),
    }


# Calculate the body mass index from the profile.
def get_bmi(profile):
    height_m = float(profile.height_cm) / 100
    bmi = float(profile.weight_kg) / (height_m * height_m)
    if get_age(profile.date_of_birth) < 20:
        # The ranges below are only for adults.
        status = "—"
    elif bmi < 18.5:
        status = "Underweight"
    elif bmi < 25:
        status = "Healthy range"
    elif bmi < 30:
        status = "Overweight"
    else:
        status = "Obesity range"
    return {"value": round(bmi, 1), "status": status}


# Count the habits done on one day: water goal, sleep logged, weight logged.
def get_habits_done(water, sleep, weight, day):
    done = 0
    if water["remaining"] == 0:
        done += 1
    if sleep["last_night"]:
        done += 1
    if weight["latest"] and weight["latest"].date == day:
        done += 1
    return {"done": done, "total": 3, "percent": get_percent(done, 3)}
