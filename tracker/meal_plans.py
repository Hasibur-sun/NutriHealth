from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import MealPlan, MealPlanItem, Recipe

# Functions for the 7-day meal plans. The views use them.

# For each meal in the plan builder: the heading and the recipe categories to choose from.
BUILDER_MEALS = [
    ("breakfast", "☀ Breakfast", ["breakfast"]),
    ("lunch", "Lunch", ["lunch", "dinner"]),
    ("snack", "Snack", ["snack"]),
    ("dinner", "☾ Dinner", ["lunch", "dinner"]),
]

# The order and the names of the meals on the client's page.
CLIENT_MEALS = [
    ("breakfast", "Breakfast"), ("lunch", "Lunch"), ("dinner", "Dinner"), ("snack", "Snacks"),
]


# ---------- Finding a plan ----------

# Return the plans of a client that have not ended yet.
def get_active_plans(client):
    first_start = timezone.localdate() - timedelta(days=6)
    return MealPlan.objects.filter(client=client, start_date__gte=first_start)


# Return the newest draft or published plan that has not ended, or None.
def get_newest_plan(client):
    return get_active_plans(client).order_by("-start_date").first()


# Return the published plan the client should see now, or None.
def get_current_plan(client):
    plans = get_active_plans(client).filter(status="published")
    running = plans.filter(start_date__lte=timezone.localdate()).order_by("-start_date").first()
    # When no plan is running, show the next one.
    return running or plans.order_by("start_date").first()


# ---------- The plan builder (dietitian) ----------

# Return the name of one group of checkboxes, for example "d1-breakfast".
def get_field_name(day_number, meal_type):
    return f"d{day_number}-{meal_type}"


# Return the recipe ids of a saved plan: {"d1-breakfast": [3, 5], ...}
def get_saved_choices(plan):
    choices = {}
    if plan:
        for item in plan.mealplanitem_set.all():
            name = get_field_name(item.day_number, item.meal_type)
            choices.setdefault(name, []).append(item.recipe_id)
    return choices


# Read the ticked recipes from the form. Recipes that are not in the list are ignored.
def read_choices(post_data):
    choices = {}
    for meal_type, heading, categories in BUILDER_MEALS:
        recipes = Recipe.objects.filter(category__in=categories)
        for day_number in range(1, 8):
            name = get_field_name(day_number, meal_type)
            ticked = post_data.getlist(name)
            choices[name] = [recipe.id for recipe in recipes if str(recipe.id) in ticked]
    return choices


# Return the days that do not have any recipe yet.
def get_empty_days(choices):
    empty_days = []
    for day_number in range(1, 8):
        names = [get_field_name(day_number, meal[0]) for meal in BUILDER_MEALS]
        if not any(choices.get(name) for name in names):
            empty_days.append(day_number)
    return empty_days


# Prepare the 7 days with all recipes for the plan builder.
def get_builder_days(choices):
    recipes = list(Recipe.objects.order_by("title"))
    days = []
    for day_number in range(1, 8):
        meals = []
        for meal_type, heading, categories in BUILDER_MEALS:
            name = get_field_name(day_number, meal_type)
            meals.append({
                "type": meal_type,
                "heading": heading,
                "name": name,
                "recipes": [recipe for recipe in recipes if recipe.category in categories],
                "chosen": choices.get(name, []),
            })
        days.append({"number": day_number, "meals": meals})
    return days


# Save the plan and its recipes. Either everything is saved or nothing.
@transaction.atomic
def save_plan(client, dietitian, start_date, status, notes, choices):
    plan, created = MealPlan.objects.update_or_create(
        client=client,
        start_date=start_date,
        defaults={"dietitian": dietitian, "status": status, "notes": notes},
    )
    # Remove the old recipes and add the chosen ones.
    plan.mealplanitem_set.all().delete()
    for day_number in range(1, 8):
        for meal_type, heading, categories in BUILDER_MEALS:
            for recipe_id in choices[get_field_name(day_number, meal_type)]:
                MealPlanItem.objects.create(
                    plan=plan, day_number=day_number, meal_type=meal_type, recipe_id=recipe_id
                )
    return plan


# ---------- The client's page ----------

# Return the seven dates for the row of days. Without a plan it starts today.
def get_plan_dates(plan):
    start_date = plan.start_date if plan else timezone.localdate()
    return [
        {"number": number, "date": start_date + timedelta(days=number - 1)}
        for number in range(1, 8)
    ]


# Return the day number to show: the chosen day, or today, or day 1.
def get_day_number(plan, text):
    if text in ["1", "2", "3", "4", "5", "6", "7"]:
        return int(text)
    if plan:
        today_number = (timezone.localdate() - plan.start_date).days + 1
        if 1 <= today_number <= 7:
            return today_number
    return 1


# Return the average planned calories of one day, or None without a plan.
def get_average_calories(plan):
    if plan is None:
        return None
    items = plan.mealplanitem_set.select_related("recipe")
    return round(sum(item.recipe.calories for item in items) / 7)


# Add up the macros. It is None if there are no recipes or a number is missing.
def get_macros(recipes):
    macros = {}
    for name in ["protein", "carbs", "fat"]:
        values = [getattr(recipe, name) for recipe in recipes]
        if not values or None in values:
            return None
        macros[name] = sum(values)

    # Protein and carbs have 4 kcal per gram, and fat has 9.
    energy = {"protein": macros["protein"] * 4, "carbs": macros["carbs"] * 4, "fat": macros["fat"] * 9}
    total = sum(energy.values())
    if total:
        macros["widths"] = [round(value / total * 100) for value in energy.values()]
    return macros


# Collect the menu of one day: the four meals, the calories and the macros.
def get_day_menu(plan, day_number):
    items = []
    if plan:
        items = list(plan.mealplanitem_set.filter(day_number=day_number).select_related("recipe"))
    meals = []
    for meal_type, label in CLIENT_MEALS:
        recipes = [item.recipe for item in items if item.meal_type == meal_type]
        meals.append({
            "type": meal_type,
            "label": label,
            "recipes": recipes,
            "calories": sum(recipe.calories for recipe in recipes),
        })
    return {
        "meals": meals,
        "calories": sum(meal["calories"] for meal in meals),
        "macros": get_macros([item.recipe for item in items]),
    }


# Return the other published plans of the client, newest first, with their status.
def get_other_plans(client, shown_plan):
    today = timezone.localdate()
    plans = MealPlan.objects.filter(client=client, status="published").order_by("-start_date")
    rows = []
    for plan in plans:
        if plan == shown_plan:
            continue
        if plan.start_date > today:
            label = "Upcoming"
        elif plan.get_end_date() < today:
            label = "Completed"
        else:
            # The plan has not ended, but a newer plan is used now.
            label = "Archived"
        rows.append({"plan": plan, "label": label, "calories": get_average_calories(plan)})
    return rows


# ---------- Recipes ----------

# Return the recipes of one filter button on the client's plan page.
def filter_recipes(name):
    recipes = Recipe.objects.select_related("dietitian").order_by("-id")
    if name == "breakfast":
        return recipes.filter(category="breakfast")
    if name == "vegetarian":
        return recipes.filter(is_vegetarian=True)
    if name == "quick":
        return [recipe for recipe in recipes if (recipe.get_total_minutes() or 999) <= 15]
    return recipes
