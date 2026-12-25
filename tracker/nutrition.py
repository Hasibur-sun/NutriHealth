from datetime import date, timedelta

from django.utils import timezone

from .models import CalorieLimit, Meal, MealItem

# Functions that calculate targets and totals. The views use them.

# How much each activity level raises the calories a body needs.
ACTIVITY_FACTORS = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "high": 1.725}

# Calories to add or remove each day for the user's goal.
GOAL_CHANGES = {"lose-weight": -500, "gain-weight": 300}

MEAL_IMAGES = {
    "breakfast": "images/meal-toast-egg.jpg",
    "lunch": "images/meal-grain-bowl.jpg",
    "snack": "images/meal-apple-nuts.jpg",
    "dinner": "images/meal-herb-salmon.jpg",
}


# Return the age in years.
def get_age(date_of_birth):
    today = date.today()
    had_birthday = (today.month, today.day) >= (date_of_birth.month, date_of_birth.day)
    age = today.year - date_of_birth.year
    return age if had_birthday else age - 1


# Estimate the daily targets from the profile (Mifflin-St Jeor formula).
def get_targets(profile):
    base = 10 * float(profile.weight_kg) + 6.25 * float(profile.height_cm)
    base = base - 5 * get_age(profile.date_of_birth)
    base = base + 5 if profile.sex == "male" else base - 161

    calories = base * ACTIVITY_FACTORS[profile.activity_level]
    calories = calories + GOAL_CHANGES.get(profile.primary_goal, 0)
    # Never suggest less than 1,200 kcal. Round to the nearest 10.
    calories = max(1200, round(calories / 10) * 10)
    return split_calories(calories)


# Divide the calories of a day into protein, carbs and fat.
def split_calories(calories):
    # 25% of the calories from protein, 45% from carbs and 30% from fat.
    # Protein and carbs have 4 kcal per gram, and fat has 9.
    return {
        "calories": calories,
        "protein": round(calories * 0.25 / 4),
        "carbs": round(calories * 0.45 / 4),
        "fat": round(calories * 0.30 / 9),
    }


# Return the limit the dietitian set for this date, or None.
def get_calorie_limit(user, day):
    return CalorieLimit.objects.filter(client=user, date=day).first()


# Add up the calories and macros of a list of meal items.
def add_up(items):
    totals = {"calories": 0, "protein": 0, "carbs": 0, "fat": 0}
    for item in items:
        totals["calories"] += item.food.calories * item.servings
        totals["protein"] += item.food.protein * item.servings
        totals["carbs"] += item.food.carbs * item.servings
        totals["fat"] += item.food.fat * item.servings
    return totals


# Return how many percent of the target is reached.
def get_percent(amount, target):
    # Do not divide by 0, for example when a very small limit gives a target of 0 g.
    if target == 0:
        return 0
    return round(float(amount) / target * 100)


# Return the calories and macros the user ate on one day.
def get_day_totals(user, day):
    items = MealItem.objects.filter(meal__user=user, meal__eaten_at__date=day)
    return add_up(items.select_related("food"))


# Collect everything the pages show about one day of meals.
def get_day_summary(user, day):
    totals = get_day_totals(user, day)
    # A limit from the dietitian is used instead of the calculated target.
    limit = get_calorie_limit(user, day)
    if limit:
        targets = split_calories(limit.calories)
    else:
        targets = get_targets(user.profile)
    percents = {}
    bar_widths = {}
    for name in totals:
        percents[name] = get_percent(totals[name], targets[name])
        # A bar cannot be wider than 100%.
        bar_widths[name] = min(percents[name], 100)
    return {
        "totals": totals,
        "targets": targets,
        "has_limit": limit is not None,
        "percents": percents,
        "bar_widths": bar_widths,
        "remaining": max(targets["calories"] - totals["calories"], 0),
        "over": max(totals["calories"] - targets["calories"], 0),
    }


# Return the four meal types of one day, each with its logged meals.
def get_meal_groups(user, day):
    groups = []
    for meal_type, label in Meal.MEAL_TYPE_CHOICES:
        meals = Meal.objects.filter(user=user, meal_type=meal_type, eaten_at__date=day)
        rows = []
        for meal in meals.order_by("eaten_at"):
            items = meal.mealitem_set.select_related("food").order_by("id")
            rows.append({
                "meal": meal,
                "names": ", ".join(item.food.name for item in items),
                "servings": sum(item.servings for item in items),
                "totals": add_up(items),
            })
        groups.append({
            "type": meal_type,
            "label": label,
            "image": MEAL_IMAGES[meal_type],
            "rows": rows,
        })
    return groups


# Return the calories and the target of each of the last 30 days, oldest day first.
def get_daily_calories(user):
    today = timezone.localdate()
    calories = {}
    for days_ago in range(29, -1, -1):
        calories[today - timedelta(days=days_ago)] = 0

    items = MealItem.objects.filter(
        meal__user=user, meal__eaten_at__date__gte=today - timedelta(days=29)
    )
    for item in items.select_related("food", "meal"):
        day = timezone.localdate(item.meal.eaten_at)
        if day in calories:
            calories[day] += item.food.calories * item.servings

    # Start with the calculated target. Days with a dietitian limit replace it.
    targets = dict.fromkeys(calories, get_targets(user.profile)["calories"])
    for limit in CalorieLimit.objects.filter(client=user, date__in=list(calories)):
        targets[limit.date] = limit.calories
    return [
        {"date": str(day), "calories": total, "target": targets[day]}
        for day, total in calories.items()
    ]
