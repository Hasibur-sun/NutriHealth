from datetime import date

from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from .chat import get_conversation, get_name
from .habits import format_minutes
from .models import Food, Meal, MealPlan, Recipe, SleepEntry, WaterEntry, WeightEntry

# Functions for the search page. Each one searches one heading and returns rows
# with a title, a detail and a link. icontains means: contains this text, in
# capital or small letters.

MAX_RESULTS = 10

# The pages and settings that can be found: title, detail, page name and section.
PAGES = [
    ("Build a balanced plate, one choice at a time", "Article", "recipes_guides", "#dietitian-guides"),
    ("Make meal prep work for your week", "Article", "recipes_guides", "#dietitian-guides"),
    ("Small ways to add more plants", "Article", "recipes_guides", "#dietitian-guides"),
    ("Personal details", "Full name, email address, date of birth, time zone", "user_profile", "#personal-details"),
    ("Health profile", "Height, weight, activity level, primary focus, dietary needs", "user_profile", "#health-profile"),
    ("Preferences & reminders", "Measurement units, daily reminders", "user_profile", "#preferences"),
    ("Security", "Update password, log out", "user_profile", "#security"),
]


# Make one row for the search page.
def make_row(title, detail, link):
    return {"title": title, "detail": detail, "link": link}


# Write a date like "25 December 2026".
def show_date(day):
    return date_format(day, "j F Y")


# Find the user's own meals by food name or meal type.
def search_meals(user, text):
    meals = Meal.objects.filter(user=user).filter(
        Q(mealitem__food__name__icontains=text) | Q(meal_type__icontains=text)
    )
    rows = []
    # distinct() shows a meal once, even if two of its foods match.
    for meal in meals.distinct().order_by("-eaten_at")[:MAX_RESULTS]:
        names = ", ".join(item.food.name for item in meal.mealitem_set.select_related("food"))
        day = show_date(timezone.localdate(meal.eaten_at))
        link = reverse("edit_meal", args=[meal.id]) + "#meal-logger"
        rows.append(make_row(names, f"{meal.get_meal_type_display()} · {day}", link))
    return rows


# Find foods by name or category.
def search_foods(text):
    foods = Food.objects.filter(Q(name__icontains=text) | Q(category__icontains=text))
    link = reverse("meals") + "#meal-logger"
    return [
        make_row(food.name, f"{food.calories} kcal · per {food.serving}", link)
        for food in foods.order_by("name")[:MAX_RESULTS]
    ]


# Find recipes by title, ingredient or category.
def search_recipes(text):
    recipes = Recipe.objects.filter(
        Q(title__icontains=text) | Q(ingredients__icontains=text) | Q(category__icontains=text)
    )
    return [
        make_row(
            recipe.title,
            f"{recipe.get_category_display()} · {recipe.calories} kcal",
            f"{reverse('recipes_guides')}#recipe-{recipe.id}",
        )
        for recipe in recipes.order_by("title")[:MAX_RESULTS]
    ]


# Find the user's own published plans by dietitian, notes or recipe.
def search_plans(user, text):
    plans = MealPlan.objects.filter(client=user, status="published").filter(
        Q(dietitian__first_name__icontains=text)
        | Q(dietitian__last_name__icontains=text)
        | Q(notes__icontains=text)
        | Q(mealplanitem__recipe__title__icontains=text)
    )
    return [
        make_row(
            f"Meal plan from {show_date(plan.start_date)}",
            f"Prepared by {plan.get_author()}",
            f"{reverse('meal_plans')}?plan={plan.id}",
        )
        for plan in plans.distinct().order_by("-start_date")[:MAX_RESULTS]
    ]


# Find the user's own habits by "water", "sleep" or "weight", or by a date.
def search_habits(user, text):
    water = WaterEntry.objects.filter(user=user).order_by("-drunk_at")
    sleep = SleepEntry.objects.filter(user=user).order_by("-date")
    weight = WeightEntry.objects.filter(user=user).order_by("-date")
    try:
        day = date.fromisoformat(text)
    except ValueError:
        # The text is not a date, so keep only the habit with this name.
        word = text.lower()
        water = water if word == "water" else water.none()
        sleep = sleep if word == "sleep" else sleep.none()
        weight = weight if word == "weight" else weight.none()
    else:
        water = water.filter(drunk_at__date=day)
        sleep = sleep.filter(date=day)
        weight = weight.filter(date=day)

    page = reverse("habits")
    rows = []
    for entry in sleep[:MAX_RESULTS]:
        title = f"Sleep: {format_minutes(entry.get_minutes())}"
        rows.append(make_row(title, show_date(entry.date), f"{page}?date={entry.date}#sleep"))
    for entry in weight[:MAX_RESULTS]:
        title = f"Weight: {entry.weight_kg} kg"
        rows.append(make_row(title, show_date(entry.date), f"{page}?date={entry.date}#weight"))
    for entry in water[:MAX_RESULTS]:
        day = timezone.localdate(entry.drunk_at)
        title = f"Water: {entry.amount_ml} ml"
        rows.append(make_row(title, show_date(day), f"{page}?date={day}#hydration"))
    return rows[:MAX_RESULTS]


# Find messages in the chat with the current dietitian.
def search_messages(user, text):
    dietitian = user.profile.dietitian
    if dietitian is None:
        return []
    found = get_conversation(user, dietitian).filter(text__icontains=text).order_by("-id")
    # ?all=yes also shows the earlier messages of the chat.
    link = reverse("client_messages") + "?all=yes"
    rows = []
    for message in found[:MAX_RESULTS]:
        sender = "You" if message.sender_id == user.id else get_name(dietitian)
        day = show_date(timezone.localdate(message.created_at))
        rows.append(make_row(message.text, f"{sender} · {day}", link))
    return rows


# Find articles and profile settings in the fixed list at the top.
def search_pages(text):
    text = text.lower()
    return [
        make_row(title, detail, reverse(page) + section)
        for title, detail, page, section in PAGES
        if text in title.lower() or text in detail.lower()
    ]


# Search everything. Headings without results are left out.
def search_everything(user, text):
    groups = [
        ("Meals", search_meals(user, text)),
        ("Foods", search_foods(text)),
        ("Recipes", search_recipes(text)),
        ("Meal plans", search_plans(user, text)),
        ("Habits", search_habits(user, text)),
        ("Messages", search_messages(user, text)),
        ("Pages", search_pages(text)),
    ]
    return [(heading, rows) for heading, rows in groups if rows]
