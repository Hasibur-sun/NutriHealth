from datetime import date, datetime, timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.views.decorators.http import require_POST

from .chat import (
    PAGE_SIZE,
    add_dates,
    count_unread,
    get_client_conversations,
    get_conversation,
    get_dietitian_conversations,
    get_initials,
    get_name,
    get_recent_messages,
    mark_as_read,
)
from .clients import (
    count_clients_with_plan,
    get_client_info,
    get_clients,
    get_meal_rows,
    get_recent_meals,
    get_review_queue,
    get_weight_history,
    search_clients,
)
from .forms import (
    AddUserForm,
    AssignDietitianForm,
    CalorieLimitForm,
    DietitianApplicationForm,
    DietitianRegisterForm,
    FoodForm,
    HealthProfileForm,
    LoginForm,
    MealForm,
    MealPlanForm,
    MessageForm,
    PersonalDetailsForm,
    PreferencesForm,
    ProfileStep1Form,
    ProfileStep2Form,
    ProfileStep3Form,
    RecipeForm,
    RegisterForm,
    SleepForm,
    SleepGoalForm,
    WaterForm,
    WeightForm,
)
from .habits import (
    get_bmi,
    get_habits_done,
    get_sleep_summary,
    get_water_summary,
    get_weight_summary,
)
from .meal_plans import (
    filter_recipes,
    get_average_calories,
    get_builder_days,
    get_current_plan,
    get_day_menu,
    get_day_number,
    get_empty_days,
    get_newest_plan,
    get_other_plans,
    get_plan_dates,
    get_saved_choices,
    read_choices,
    save_plan,
)
from .models import (
    CalorieLimit,
    DietitianProfile,
    FavoriteFood,
    Food,
    Meal,
    MealItem,
    MealPlan,
    Message,
    Notification,
    Profile,
    Recipe,
    SleepEntry,
    User,
    WaterEntry,
    WeightEntry,
)
from .notifications import add_notification, check_calorie_limit
from .nutrition import (
    get_calorie_limit,
    get_daily_calories,
    get_day_summary,
    get_meal_groups,
    get_percent,
)
from .reports import get_report
from .search import search_everything


# ---------- Small helper functions ----------

# Return True if this account is a dietitian that the admin has approved.
def is_approved_dietitian(user):
    return DietitianProfile.objects.filter(user=user, status="approved").exists()


# Return the first profile step that is not finished, or None if all are done.
def get_unfinished_step(user):
    profile, created = Profile.objects.get_or_create(user=user)
    if not (profile.date_of_birth and profile.sex and profile.height_cm and profile.weight_kg):
        return "profile_step_1"
    if not (profile.activity_level and profile.eating_style and profile.meals_per_day):
        return "profile_step_2"
    if not profile.primary_goal:
        return "profile_step_3"
    return None


# Return the name of the page this account should see after login.
# The role comes from the database, not from the login page.
def get_start_page(user):
    if user.role == "admin":
        return "admin_dashboard"
    if user.role == "dietitian":
        if is_approved_dietitian(user):
            return "dietitian_dashboard"
        return "application_status"
    return get_unfinished_step(user) or "overview"


# Return True for a normal user who has finished the profile setup.
def is_ready_user(user):
    return get_start_page(user) == "overview"


# Return True for a dietitian who is approved by the admin.
def is_ready_dietitian(user):
    return get_start_page(user) == "dietitian_dashboard"


# ---------- Public pages ----------

# Show the public landing page.
def home(request):
    return render(request, "tracker/home.html")


# Create the account from a valid registration form.
def create_account(data, role):
    first_name, _, last_name = data["full_name"].partition(" ")
    # create_user() hashes the password. The email is also the username.
    return User.objects.create_user(
        username=data["email"],
        email=data["email"],
        password=data["password"],
        first_name=first_name,
        last_name=last_name,
        role=role,
    )


# Show the registration page and create user or dietitian accounts.
def register(request):
    if request.user.is_authenticated:
        return redirect(get_start_page(request.user))

    user_form = RegisterForm()
    dietitian_form = DietitianRegisterForm()
    # Anything that is not "dietitian" becomes a normal user, never an admin.
    is_dietitian = request.POST.get("account-type") == "dietitian"

    if request.method == "POST" and is_dietitian:
        dietitian_form = DietitianRegisterForm(request.POST)
        if dietitian_form.is_valid():
            data = dietitian_form.cleaned_data
            user = create_account(data, "dietitian")
            DietitianProfile.objects.create(
                user=user, registration_number=data["professional_id"]
            )
            request.session["applicant_id"] = user.id
            return redirect("application_status")
    elif request.method == "POST":
        user_form = RegisterForm(request.POST)
        if user_form.is_valid():
            user = create_account(user_form.cleaned_data, "user")
            login(request, user)
            return redirect("profile_step_1")

    return render(request, "tracker/register.html", {
        "user_form": user_form,
        "dietitian_form": dietitian_form,
        "is_dietitian": is_dietitian,
    })


# Return an error message if this account may not log in, or "" if it may.
def get_login_error(user):
    if user is None:
        return "The email or password is not correct."
    if user.role == "dietitian":
        if DietitianProfile.objects.filter(user=user, status="rejected").exists():
            return "Your dietitian application was not approved."
    return ""


# Show the login page, check the password and send each role to its own page.
def login_page(request):
    if request.user.is_authenticated:
        return redirect(get_start_page(request.user))

    form = LoginForm()
    error = ""
    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data["email"].lower()
            password = form.cleaned_data["password"]
            user = authenticate(request, username=email, password=password)
            error = get_login_error(user)
            if not error:
                return finish_login(request, user, form.cleaned_data["remember"])

    return render(request, "tracker/login.html", {
        "form": form,
        "error": error,
        "selected_role": request.POST.get("role", "user"),
    })


# Log the account in. Dietitians who are still waiting are not logged in.
def finish_login(request, user, remember):
    if user.role == "dietitian" and not is_approved_dietitian(user):
        # Remember who is asking, so the status page can show the real status.
        request.session["applicant_id"] = user.id
        return redirect("application_status")
    login(request, user)
    if not remember:
        # 0 means: forget the login when the browser is closed.
        request.session.set_expiry(0)
    return redirect(get_start_page(user))


# Log out and go back to the login page.
@require_POST
def logout_page(request):
    logout(request)
    return redirect("login")


# Save the "Apply for dietitian access" form that is on the login page.
@require_POST
def apply_dietitian(request):
    application_form = DietitianApplicationForm(request.POST)
    message = ""
    if application_form.is_valid():
        data = application_form.cleaned_data
        # applicant_id is saved in the session when a waiting dietitian registers or
        # logs in from this browser. Without it, no row is found and nothing is saved.
        saved = DietitianProfile.objects.filter(
            user_id=request.session.get("applicant_id"),
            user__email=data["email"].lower(),
            status="pending",
        ).update(
            specialty=data["specialty"],
            experience_years=data["experience"],
            institution=data["institution"],
        )
        if saved:
            message = "Thank you. The admin will see these details."
        else:
            message = (
                "Nothing was saved. First create a dietitian account or sign in "
                "with your dietitian email, then send this form again."
            )
    return render(request, "tracker/login.html", {
        "form": LoginForm(),
        "application_form": application_form,
        "application_message": message,
        "selected_role": "dietitian",
    })


# Show a waiting or approved dietitian the status of the application.
# Everybody else goes to the login page.
def application_status(request):
    applicant_id = request.user.id or request.session.get("applicant_id")
    profile = DietitianProfile.objects.filter(user_id=applicant_id).first()
    if profile and profile.status == "approved":
        return render(request, "tracker/dietitian/application_approved.html")
    if profile and profile.status == "pending":
        return render(request, "tracker/dietitian/application_status.html")
    # Log out a rejected dietitian. Otherwise the login page would send them back here.
    if request.user.is_authenticated and request.user.role == "dietitian":
        logout(request)
    return redirect("login")


# ---------- Profile setup (users only) ----------

# Save a weight as today's entry in the weight history of the habits page.
def save_weight_today(user, weight_kg):
    WeightEntry.objects.update_or_create(
        user=user, date=timezone.localdate(), defaults={"weight_kg": weight_kg}
    )


# Show and save one profile step. The three step views below use this.
def profile_step(request, step_number, form_class, next_page):
    if request.user.role != "user":
        return redirect(get_start_page(request.user))

    profile, created = Profile.objects.get_or_create(user=request.user)
    form = form_class(instance=profile)
    if request.method == "POST":
        form = form_class(request.POST, instance=profile)
        save_and_exit = "save_and_exit" in request.POST
        if save_and_exit:
            # The user is leaving early, so empty answers are allowed.
            for field in form.fields.values():
                field.required = False
        if form.is_valid():
            form.save()
            # Only step 1 has a weight. It is empty if the user left early.
            if "weight_kg" in form.changed_data and profile.weight_kg:
                save_weight_today(request.user, profile.weight_kg)
            return redirect("home" if save_and_exit else next_page)
    template = f"tracker/profile_step_{step_number}.html"
    return render(request, template, {"form": form, "step_number": step_number})


# Step 1: date of birth, sex, height and weight.
@login_required
def profile_step_1(request):
    return profile_step(request, 1, ProfileStep1Form, "profile_step_2")


# Step 2: activity, eating preference and meals per day.
@login_required
def profile_step_2(request):
    return profile_step(request, 2, ProfileStep2Form, "profile_step_3")


# Step 3: goal and habits. After this, go to the overview.
@login_required
def profile_step_3(request):
    return profile_step(request, 3, ProfileStep3Form, "overview")


# ---------- Meals (users only) ----------

# Show the meals page. If a meal is given, the meal logger opens it for editing.
def show_meals_page(request, meal=None):
    today = timezone.localdate()
    selected_foods = {}
    selected_type = request.GET.get("meal_type", "lunch")
    if meal:
        selected_type = meal.meal_type
        for item in meal.mealitem_set.all():
            selected_foods[item.food_id] = item.servings

    recent_items = MealItem.objects.filter(meal__user=request.user)
    favorites = FavoriteFood.objects.filter(user=request.user)
    return render(request, "tracker/meals.html", {
        "active_page": "meals",
        "search_text": "Search meals or foods",
        "summary": get_day_summary(request.user, today),
        "meal_groups": get_meal_groups(request.user, today),
        "foods": Food.objects.order_by("id"),
        "recent_food_ids": set(recent_items.values_list("food_id", flat=True)),
        "favorite_food_ids": set(favorites.values_list("food_id", flat=True)),
        "food_categories": Food.CATEGORY_CHOICES,
        "meal_types": Meal.MEAL_TYPE_CHOICES,
        "selected_type": selected_type,
        "selected_foods": selected_foods,
        "edited_meal": meal,
    })


# Read the chosen foods from the form. The inputs are named food_1, food_2...
def get_chosen_foods(post_data):
    chosen_foods = []
    for food in Food.objects.all():
        servings = post_data.get(f"food_{food.id}", "")
        if servings.isdecimal() and 1 <= int(servings) <= 99:
            chosen_foods.append((food, int(servings)))
    return chosen_foods


# Save a new or edited meal together with its foods.
def save_meal(request, meal):
    form = MealForm(request.POST, instance=meal)
    chosen_foods = get_chosen_foods(request.POST)
    if not form.is_valid() or not chosen_foods:
        remember_errors(request, form)
        if not chosen_foods:
            messages.error(request, "Choose at least one food for your meal.")
        return redirect("meals")

    # atomic() saves everything or nothing, so a meal never loses its foods.
    with transaction.atomic():
        meal = form.save()
        meal.mealitem_set.all().delete()
        for food, servings in chosen_foods:
            MealItem.objects.create(meal=meal, food=food, servings=servings)
    check_calorie_limit(request.user)
    return redirect(reverse("meals") + "#logged-meals")


# Show today's meals, and add a new meal when the form is sent.
@login_required
def meals(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    if request.method == "POST":
        return save_meal(request, Meal(user=request.user))
    return show_meals_page(request)


# Edit one of the user's own meals.
@login_required
def edit_meal(request, meal_id):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    meal = get_object_or_404(Meal, id=meal_id, user=request.user)
    if request.method == "POST":
        return save_meal(request, meal)
    return show_meals_page(request, meal)


# Delete one of the user's own meals.
@login_required
@require_POST
def delete_meal(request, meal_id):
    meal = get_object_or_404(Meal, id=meal_id, user=request.user)
    meal.delete()
    return redirect(reverse("meals") + "#logged-meals")


# Save a food as a favorite, or remove it if it is saved already. meals.js calls
# this with fetch(), so the foods chosen in the meal logger are not lost.
@login_required
@require_POST
def change_favorite(request, food_id):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    food = get_object_or_404(Food, id=food_id)
    favorite, created = FavoriteFood.objects.get_or_create(user=request.user, food=food)
    if not created:
        favorite.delete()
    return JsonResponse({"saved": created})


# ---------- Daily habits (users only) ----------

# Turn text like "2026-12-25" into a date. Wrong dates become today.
# Future dates also become today, unless allow_future is True.
def read_day(text, allow_future=False):
    today = timezone.localdate()
    try:
        day = date.fromisoformat(text or "")
    except ValueError:
        return today
    if day.year < 2000 or (day > today and not allow_future):
        return today
    return day


# Go back to one part of the habits page, on the same day as before.
def back_to_habits(day, section):
    return redirect(f"{reverse('habits')}?date={day}#{section}")


# Remember the errors of a form, so the habits page can show them.
def remember_errors(request, form):
    for errors in form.errors.values():
        for error in errors:
            messages.error(request, error)


# Show water, sleep and weight for one day. Without ?date= it is today.
@login_required
def habits(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    today = timezone.localdate()
    day = read_day(request.GET.get("date"))
    return render(request, "tracker/habits.html", {
        "active_page": "habits",
        "search_text": "Search your habits",
        "day": day,
        "is_today": day == today,
        "today": today,
        "previous_day": day - timedelta(days=1),
        "next_day": day + timedelta(days=1),
        "water": get_water_summary(request.user, day),
        "sleep": get_sleep_summary(request.user, day),
        "weight": get_weight_summary(request.user, day),
        "bmi": get_bmi(request.user.profile),
    })


# Save one drink of water on the chosen day.
@login_required
@require_POST
def add_water(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    day = read_day(request.POST.get("day"))
    form = WaterForm(request.POST)
    if form.is_valid():
        entry = form.save(commit=False)
        entry.user = request.user
        # Without a time (quick add), use the time right now.
        time = form.cleaned_data["time"] or timezone.localtime().time()
        entry.drunk_at = timezone.make_aware(datetime.combine(day, time))
        if entry.drunk_at > timezone.now():
            messages.error(request, "The time cannot be in the future.")
        else:
            entry.save()
    else:
        remember_errors(request, form)
    return back_to_habits(day, "hydration")


# Delete one of the user's own drinks.
@login_required
@require_POST
def delete_water(request, entry_id):
    entry = get_object_or_404(WaterEntry, id=entry_id, user=request.user)
    day = timezone.localdate(entry.drunk_at)
    entry.delete()
    return back_to_habits(day, "hydration")


# Save the sleep of the chosen day. Saving again replaces the old times.
@login_required
@require_POST
def save_sleep(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    day = read_day(request.POST.get("day"))
    form = SleepForm(request.POST)
    if form.is_valid():
        SleepEntry.objects.update_or_create(
            user=request.user, date=day, defaults=form.cleaned_data
        )
    else:
        remember_errors(request, form)
    return back_to_habits(day, "sleep")


# Save how many hours the user wants to sleep.
@login_required
@require_POST
def save_sleep_goal(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    form = SleepGoalForm(request.POST, instance=request.user.profile)
    if form.is_valid():
        form.save()
    else:
        remember_errors(request, form)
    return back_to_habits(read_day(request.POST.get("day")), "sleep")


# Save the weight for the date in the form. Saving again replaces the old weight.
@login_required
@require_POST
def save_weight(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    form = WeightForm(request.POST)
    if not form.is_valid():
        remember_errors(request, form)
        return back_to_habits(read_day(request.POST.get("day")), "weight")

    day = form.cleaned_data["date"]
    WeightEntry.objects.update_or_create(
        user=request.user, date=day, defaults={"weight_kg": form.cleaned_data["weight_kg"]}
    )
    # The profile keeps the newest weight, because the calorie target uses it.
    newest = WeightEntry.objects.filter(user=request.user).order_by("-date").first()
    profile = request.user.profile
    profile.weight_kg = newest.weight_kg
    profile.save()
    return back_to_habits(day, "weight")


# ---------- Dashboards ----------

# User dashboard. Other roles are sent to their own page.
@login_required
def overview(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    today = timezone.localdate()
    water = get_water_summary(request.user, today)
    sleep = get_sleep_summary(request.user, today)
    weight = get_weight_summary(request.user, today)
    return render(request, "tracker/overview.html", {
        "active_page": "overview",
        "search_text": "Search your overview",
        "summary": get_day_summary(request.user, today),
        "meal_groups": get_meal_groups(request.user, today),
        "daily_calories": get_daily_calories(request.user),
        "water": water,
        "sleep": sleep,
        "habits_done": get_habits_done(water, sleep, weight, today),
    })


# ---------- Meal plans and recipes (users only) ----------

# Show the user's meal plan. ?day=3 shows day 3, and ?plan=5 shows another plan.
@login_required
def meal_plans(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    plan = get_current_plan(request.user)
    plan_id = request.GET.get("plan", "")
    if plan_id.isdecimal():
        # Drafts and the plans of other users give "404 not found".
        plan = get_object_or_404(
            MealPlan, id=plan_id, client=request.user, status="published"
        )
    day_number = get_day_number(plan, request.GET.get("day"))
    dates = get_plan_dates(plan)
    recipe_filter = request.GET.get("recipes", "all")
    return render(request, "tracker/meal_plans.html", {
        "active_page": "meal_plans",
        "search_text": "Search plans and recipes",
        "plan": plan,
        "average_calories": get_average_calories(plan),
        "dates": dates,
        "day": dates[day_number - 1],
        "today": timezone.localdate(),
        "menu": get_day_menu(plan, day_number),
        "other_plans": get_other_plans(request.user, plan),
        "recipes": filter_recipes(recipe_filter),
        "recipe_filter": recipe_filter,
    })


# Show all recipes and the articles.
@login_required
def recipes_guides(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    recipes = Recipe.objects.select_related("dietitian").order_by("-id")
    return render(request, "tracker/recipes_guides.html", {
        "active_page": "recipes_guides",
        "search_text": "Search recipes and guides",
        "recipes": recipes,
        "featured": recipes.first(),
    })


# ---------- Dietitian workspace (approved dietitians only) ----------

# Return the profile of a client. A client of another dietitian gives "404 not found".
def get_own_client(dietitian, client_id):
    return get_object_or_404(
        Profile, user_id=client_id, user__role="user", user__is_active=True, dietitian=dietitian
    )


# Dietitian dashboard with the number of clients and who needs attention.
@login_required
def dietitian_dashboard(request):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    clients = get_clients(request.user)
    plan_count = count_clients_with_plan(clients)
    return render(request, "tracker/dietitian/dashboard.html", {
        "active_page": "dashboard",
        "unread_count": count_unread(request.user),
        "client_count": len(clients),
        "plan_count": plan_count,
        "without_plan": len(clients) - plan_count,
        "plan_percent": get_percent(plan_count, len(clients)),
        "review_queue": get_review_queue(clients),
        "recent_meals": get_recent_meals(request.user),
        "recent_messages": get_recent_messages(request.user),
        "today": timezone.localdate(),
        "yesterday": timezone.localdate() - timedelta(days=1),
    })


# Show the dietitian's own clients. ?q= searches by name or client ID.
@login_required
def clients(request):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    all_clients = get_clients(request.user)
    plan_count = count_clients_with_plan(all_clients)
    search = request.GET.get("q", "")
    return render(request, "tracker/dietitian/clients.html", {
        "active_page": "clients",
        "unread_count": count_unread(request.user),
        "client_count": len(all_clients),
        "plan_count": plan_count,
        "without_plan": len(all_clients) - plan_count,
        "clients": search_clients(all_clients, search),
        "search": search,
    })


# Show one client: health profile, weight history and the meals of one day.
@login_required
def client_details(request, client_id):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    profile = get_own_client(request.user, client_id)
    day = read_day(request.GET.get("date"), allow_future=True)
    meal_rows = get_meal_rows(profile.user, day)
    return render(request, "tracker/dietitian/client_details.html", {
        "client": get_client_info(profile),
        "weight": get_weight_history(profile.user),
        "day": day,
        "meal_rows": meal_rows,
        "total_calories": sum(row["calories"] for row in meal_rows),
        "limit": get_calorie_limit(profile.user, day),
        # A link with a date opens the "Meal Logs" tab.
        "show_meals": "date" in request.GET,
    })


# Save the calorie limit of one client for one date. Saving again replaces it.
@login_required
@require_POST
def save_calorie_limit(request, client_id):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    profile = get_own_client(request.user, client_id)
    # The inputs are called "limit-date" and "limit-calories", so the prefix is "limit".
    form = CalorieLimitForm(request.POST, prefix="limit")
    if form.is_valid():
        CalorieLimit.objects.update_or_create(
            client=profile.user,
            date=form.cleaned_data["date"],
            defaults={"calories": form.cleaned_data["calories"]},
        )
        # With a lower limit, today's meals can suddenly be too much.
        if is_ready_user(profile.user):
            check_calorie_limit(profile.user)
    else:
        remember_errors(request, form)
    day = read_day(request.POST.get("limit-date"), allow_future=True)
    return redirect(f"{reverse('client_details', args=[client_id])}?date={day}")


# Show the clients with the status of their newest meal plan.
@login_required
def dietitian_meal_plans(request):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    clients = get_clients(request.user)
    for client in clients:
        client["plan"] = get_newest_plan(client["user"])
    statuses = [client["plan"].status for client in clients if client["plan"]]
    return render(request, "tracker/dietitian/meal_plans.html", {
        "active_page": "meal-plans",
        "unread_count": count_unread(request.user),
        "clients": clients,
        "published_count": statuses.count("published"),
        "draft_count": statuses.count("draft"),
    })


# Return the plan to open in the builder: the plan with the chosen start date,
# or the newest plan. It is None if there is no plan yet.
def get_builder_plan(client, start_text):
    if start_text:
        start_date = read_day(start_text, allow_future=True)
        return MealPlan.objects.filter(client=client, start_date=start_date).first()
    return get_newest_plan(client)


# Return the mistakes in the plan form. An empty list means everything is fine.
def get_plan_errors(client, form, choices, action, opened_plan_id):
    if not form.is_valid():
        return [error for errors in form.errors.values() for error in errors]

    errors = []
    start_date = form.cleaned_data["start_date"]
    existing = MealPlan.objects.filter(client=client, start_date=start_date).first()
    # A saved plan keeps its start date, so the date must still belong to the opened plan.
    if opened_plan_id and (existing is None or str(existing.id) != opened_plan_id):
        errors.append("The start date of a saved plan cannot be changed.")
    # Do not replace another plan that the dietitian did not open.
    elif existing and not opened_plan_id:
        errors.append("This client already has a plan that starts on this date.")
    empty_days = get_empty_days(choices)
    if action == "publish" and empty_days:
        days = ", ".join(str(day) for day in empty_days)
        errors.append(f"Choose at least one recipe for every day. Empty: day {days}.")
    return errors


# Return what the plan form shows when the page opens: the saved plan or an empty form.
def get_saved_answers(plan, start_text):
    if plan is None:
        start_date = read_day(start_text, allow_future=True)
        return {"choices": {}, "start_value": str(start_date), "notes": "", "plan_id": ""}
    return {
        "choices": get_saved_choices(plan),
        "start_value": str(plan.start_date),
        "notes": plan.notes,
        "plan_id": plan.id,
    }


# Return what the dietitian sent, so the form can show it again after a mistake.
def get_sent_answers(post_data):
    return {
        "choices": read_choices(post_data),
        "start_value": post_data.get("start_date", ""),
        "notes": post_data.get("notes", ""),
        "plan_id": post_data.get("plan_id", ""),
    }


# Save the plan as a draft or publish it. The client gets a notification of a published plan.
def save_and_notify(dietitian, client, form, choices, action):
    status = "published" if action == "publish" else "draft"
    plan = save_plan(
        client, dietitian, form.cleaned_data["start_date"], status,
        form.cleaned_data["notes"], choices,
    )
    if status == "published":
        add_notification(
            client,
            f"{get_name(dietitian)} published a meal plan for you.",
            f"{reverse('meal_plans')}?plan={plan.id}",
        )
    return plan


# Create or change the 7-day meal plan of one client.
@login_required
def plan_builder(request, client_id):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    profile = get_own_client(request.user, client_id)
    client = profile.user
    start_text = request.GET.get("start")
    plan = get_builder_plan(client, start_text)
    answers = get_saved_answers(plan, start_text)
    errors = []

    if request.method == "POST":
        form = MealPlanForm(request.POST)
        answers = get_sent_answers(request.POST)
        action = request.POST.get("action")
        errors = get_plan_errors(client, form, answers["choices"], action, answers["plan_id"])
        if not errors:
            plan = save_and_notify(request.user, client, form, answers["choices"], action)
            address = reverse("plan_builder", args=[client_id])
            return redirect(f"{address}?start={plan.start_date}&saved=yes")

    return render(request, "tracker/dietitian/plan_builder.html", {
        "client": get_client_info(profile),
        "current_plan": get_newest_plan(client),
        "weight": get_weight_history(client),
        "recent_meals": Meal.objects.filter(user=client).order_by("-eaten_at")[:3],
        "plan": plan,
        "plan_id": answers["plan_id"],
        "days": get_builder_days(answers["choices"]),
        "start_value": answers["start_value"],
        "notes": answers["notes"],
        "errors": errors,
        # After saving, show the preview instead of the form.
        "saved": plan is not None and "saved" in request.GET and not errors,
    })


# Show the guides and recipes, and save a new recipe.
@login_required
def resources(request):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    form = RecipeForm()
    if request.method == "POST":
        form = RecipeForm(request.POST, request.FILES)
        if form.is_valid():
            recipe = form.save(commit=False)
            recipe.dietitian = request.user
            recipe.save()
            return redirect(reverse("resources") + "?saved=yes")
    recipes = Recipe.objects.select_related("dietitian").order_by("-id")
    return render(request, "tracker/dietitian/resources.html", {
        "active_page": "resources",
        "unread_count": count_unread(request.user),
        "recipes": recipes,
        # The two PDF guides are files in static/.
        "resource_count": recipes.count() + 2,
        "form": form,
        "categories": Meal.MEAL_TYPE_CHOICES,
        "saved": "saved" in request.GET,
    })


# ---------- Messages (clients and their dietitian) ----------

# Return the other person of a conversation, or "404 not found" if it is not allowed.
# A client may only write to the assigned dietitian, a dietitian only to own clients.
def get_chat_partner(user, person_id):
    if is_ready_dietitian(user):
        return get_own_client(user, person_id).user
    if is_ready_user(user) and user.profile.dietitian_id == person_id:
        return user.profile.dietitian
    raise Http404("This conversation does not exist.")


# Collect what the message templates need. partner is None if there is nobody to write to.
def get_chat_context(request, partner, chat_messages):
    if request.user.role == "dietitian":
        conversations = get_dietitian_conversations(request.user)
    else:
        conversations = get_client_conversations(request.user)
    return {
        "active_page": "messages",
        "today": timezone.localdate(),
        "partner": partner,
        "partner_name": get_name(partner) if partner else "",
        "chat_messages": chat_messages,
        "last_id": chat_messages[-1].id if chat_messages else 0,
        "conversations": conversations,
        "unread_count": count_unread(request.user),
    }


# Show the client's conversation with the assigned dietitian.
@login_required
def client_messages(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    dietitian = request.user.profile.dietitian
    chat_messages = []
    has_earlier = False
    if dietitian:
        chat_messages = list(get_conversation(request.user, dietitian))
        # Show only the newest messages, unless the user asked for all of them.
        if len(chat_messages) > PAGE_SIZE and "all" not in request.GET:
            has_earlier = True
            chat_messages = chat_messages[-PAGE_SIZE:]
        mark_as_read(request.user, dietitian)
    context = get_chat_context(request, dietitian, add_dates(chat_messages))
    context["search_text"] = "Search conversations"
    context["has_earlier"] = has_earlier
    return render(request, "tracker/client_messages.html", context)


# Open the first conversation in the list of the dietitian.
@login_required
def dietitian_messages(request):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    conversations = get_dietitian_conversations(request.user)
    if conversations:
        return redirect("dietitian_conversation", conversations[0]["user"].id)
    # There are no clients yet, so show the empty page.
    context = get_chat_context(request, None, [])
    return render(request, "tracker/dietitian/messages.html", context)


# Show the dietitian's conversation with one client.
@login_required
def dietitian_conversation(request, client_id):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    profile = get_own_client(request.user, client_id)
    chat_messages = list(get_conversation(request.user, profile.user))
    mark_as_read(request.user, profile.user)
    context = get_chat_context(request, profile.user, add_dates(chat_messages))
    context["client"] = get_client_info(profile)
    context["categories"] = Message.CATEGORY_CHOICES
    return render(request, "tracker/dietitian/messages.html", context)


# Save a message, then go back to the conversation.
@login_required
@require_POST
def send_message(request, person_id):
    partner = get_chat_partner(request.user, person_id)
    form = MessageForm(request.POST)
    if form.is_valid():
        message = form.save(commit=False)
        message.sender = request.user
        message.receiver = partner
        # Only a dietitian can send a recommendation.
        if request.user.role != "dietitian":
            message.category = ""
        message.save()
        # Dietitians have no notifications. They see the unread number in the sidebar.
        if partner.role == "user":
            add_notification(
                partner,
                f"{get_name(request.user)} sent you a message.",
                reverse("client_messages"),
            )
    else:
        remember_errors(request, form)
    if request.user.role == "dietitian":
        address = reverse("dietitian_conversation", args=[person_id])
    else:
        address = reverse("client_messages")
    return redirect(address + "#message-form")


# Return the messages after ?after=ID as JSON. messages.js asks for this every 5 seconds.
@login_required
def new_messages(request, person_id):
    partner = get_chat_partner(request.user, person_id)
    after = request.GET.get("after", "")
    after_id = int(after) if after.isdecimal() else 0
    conversation = get_conversation(request.user, partner)
    chat_messages = list(conversation.filter(id__gt=after_id))
    previous = conversation.filter(id__lte=after_id).last()
    mark_as_read(request.user, partner)

    # The page and this answer use the same small templates, so they look the same.
    context = get_chat_context(request, partner, add_dates(chat_messages, previous))
    folder = "tracker/includes/"
    page = "dietitian" if request.user.role == "dietitian" else "client"
    return JsonResponse({
        "last_id": context["last_id"],
        "messages_html": render_to_string(f"{folder}{page}_message_items.html", context, request),
        "conversations_html": render_to_string(f"{folder}{page}_conversations.html", context, request),
        "unread_total": context["unread_count"],
    })


# ---------- Search (users only) ----------

# Show everything that matches ?q=word. The queries are in search.py.
@login_required
def search(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    text = request.GET.get("q", "").strip()
    return render(request, "tracker/search.html", {
        "search_text": "Search NutriHealth",
        "text": text,
        "groups": search_everything(request.user, text) if text else [],
    })


# ---------- Notifications (users only) ----------

# Mark the user's own notifications as read. notifications.js calls this when the
# popover opens. last_id is the newest one on the page, so newer ones stay unread.
@login_required
@require_POST
def mark_notifications_read(request):
    last_id = request.POST.get("last_id", "")
    if last_id.isdecimal():
        Notification.objects.filter(user=request.user, id__lte=int(last_id)).update(is_read=True)
    # 204 means: done, there is nothing to show.
    return HttpResponse(status=204)


# ---------- My dietitian (users only) ----------

# Return the other approved dietitians. The search, specialty and sort come from the URL.
def find_dietitians(request, assigned):
    profiles = DietitianProfile.objects.filter(status="approved", user__is_active=True)
    if assigned:
        profiles = profiles.exclude(user=assigned)
    for word in request.GET.get("q", "").split():
        profiles = profiles.filter(
            Q(user__first_name__icontains=word)
            | Q(user__last_name__icontains=word)
            | Q(specialty__icontains=word)
        )
    specialty = request.GET.get("specialty", "")
    if specialty:
        profiles = profiles.filter(specialty=specialty)
    order = "-experience_years" if request.GET.get("sort") == "experience" else "id"
    return profiles.select_related("user").order_by(order)


# Show the assigned dietitian and the directory of the other dietitians.
@login_required
def my_dietitian(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    assigned = request.user.profile.dietitian
    approved = DietitianProfile.objects.filter(status="approved", user__is_active=True)
    specialties = approved.exclude(specialty="").order_by("specialty")
    return render(request, "tracker/my_dietitian.html", {
        "active_page": "dietitian",
        "search_text": "Search dietitians",
        # None if the admin has not assigned a dietitian yet.
        "assigned": DietitianProfile.objects.filter(user=assigned).first() if assigned else None,
        "dietitians": find_dietitians(request, assigned),
        "specialties": specialties.values_list("specialty", flat=True).distinct(),
        "search": request.GET.get("q", ""),
        "chosen_specialty": request.GET.get("specialty", ""),
        "chosen_sort": request.GET.get("sort", ""),
    })


# ---------- User profile (users only) ----------

# Show the profile page. If a form has mistakes, it is given with its name,
# so the page shows the mistakes and what the user typed.
def show_profile_page(request, form_name="", wrong_form=None):
    user = request.user
    forms = {
        "personal_form": PersonalDetailsForm(user, initial={
            "full_name": user.get_full_name(),
            "email": user.email,
            "date_of_birth": str(user.profile.date_of_birth),
        }),
        "health_form": HealthProfileForm(instance=user.profile),
        "preferences_form": PreferencesForm(instance=user.profile, initial={"units": "metric"}),
    }
    if wrong_form:
        forms[form_name] = wrong_form
    return render(request, "tracker/user_profile.html", {
        "active_page": "profile",
        "search_text": "Search profile settings",
        "name": get_name(user),
        "initials": get_initials(user),
        "activity_choices": Profile.ACTIVITY_CHOICES,
        "goal_choices": Profile.GOAL_CHOICES,
        "wrong_form": wrong_form,
        **forms,
    })


# Show the user's own profile.
@login_required
def user_profile(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    return show_profile_page(request)


# Save the name, email and date of birth.
@login_required
@require_POST
def save_personal_details(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    form = PersonalDetailsForm(request.user, request.POST)
    if not form.is_valid():
        return show_profile_page(request, "personal_form", form)

    user = request.user
    user.first_name, _, user.last_name = form.cleaned_data["full_name"].partition(" ")
    # The email is also the username, so both must change together.
    user.email = form.cleaned_data["email"]
    user.username = form.cleaned_data["email"]
    user.save()
    user.profile.date_of_birth = form.cleaned_data["date_of_birth"]
    user.profile.save()
    messages.success(request, "Your personal details are saved.")
    return redirect("user_profile")


# Save the height, weight, activity, goal and notes.
@login_required
@require_POST
def save_health_profile(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    form = HealthProfileForm(request.POST, instance=request.user.profile)
    if not form.is_valid():
        return show_profile_page(request, "health_form", form)

    profile = form.save()
    # A new weight also belongs in the weight history of the habits page.
    if "weight_kg" in form.changed_data:
        save_weight_today(request.user, profile.weight_kg)
    messages.success(request, "Your health profile is saved.")
    return redirect("user_profile")


# Save which reminders the user wants.
@login_required
@require_POST
def save_preferences(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    form = PreferencesForm(request.POST, instance=request.user.profile)
    if not form.is_valid():
        return show_profile_page(request, "preferences_form", form)
    form.save()
    messages.success(request, "Your preferences are saved. Reminders are not sent yet.")
    return redirect("user_profile")


# ---------- Change password (all roles) ----------

# Change the password of the person who is logged in. Django's form checks the old
# password and the password rules. Users do it on their profile page, and
# dietitians and admins have their own small page.
@login_required
def change_password(request):
    has_profile_page = is_ready_user(request.user)
    form = PasswordChangeForm(request.user)
    if request.method == "POST":
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            form.save()
            # Without this line, the new password would log the person out.
            update_session_auth_hash(request, form.user)
            messages.success(request, "Your password is changed.")
            return redirect("user_profile" if has_profile_page else "change_password")
        if has_profile_page:
            return show_profile_page(request, "password_form", form)
    elif has_profile_page:
        return redirect(reverse("user_profile") + "#change-password")
    return render(request, "tracker/change_password.html", {
        "form": form,
        "start_page": reverse(get_start_page(request.user)),
    })


# ---------- Admin ----------

# The picture of a new food, because the form does not ask for one.
FOOD_IMAGES = {
    "grains": "images/meal-grain-bowl.jpg",
    "proteins": "images/meal-toast-egg.jpg",
    "produce": "images/meal-chickpea-greens.jpg",
    "dairy": "images/meal-oats.jpg",
}


# Return True if this account is an admin. The role comes from the database.
def is_admin(user):
    return user.role == "admin"


# Go back to one part of the admin page.
def back_to_admin(section):
    return redirect(reverse("admin_dashboard") + "#" + section)


# Keep only the accounts whose name or email contains every search word.
def search_people(people, search):
    for word in search.split():
        people = people.filter(
            Q(first_name__icontains=word) | Q(last_name__icontains=word) | Q(email__icontains=word)
        )
    return people


# Read the two report filters. Unknown values become "week" and "regular".
def read_report_filters(request):
    period = request.GET.get("period")
    user_type = request.GET.get("type")
    if period not in ["week", "month"]:
        period = "week"
    if user_type not in ["regular", "irregular"]:
        user_type = "regular"
    return period, user_type


# Show the admin page. The forms are given when they contain mistakes.
def show_admin_page(request, user_form=None, food_form=None):
    search = request.GET.get("q", "").strip()
    users = User.objects.filter(role="user").select_related("profile")
    waiting = User.objects.filter(role="dietitian", dietitianprofile__status="pending")
    approved = DietitianProfile.objects.filter(status="approved")
    period, user_type = read_report_filters(request)
    return render(request, "tracker/admin_dashboard.html", {
        "search": search,
        # The numbers at the top always count everything.
        "user_count": users.count(),
        "pending_count": waiting.count(),
        "food_count": Food.objects.count(),
        "approved_count": approved.count(),
        # The lists only show what matches the search.
        "users": search_people(users, search).order_by("id"),
        "waiting": search_people(waiting, search).select_related("dietitianprofile").order_by("id"),
        "foods": Food.objects.filter(name__icontains=search).order_by("name"),
        "approved_dietitians": approved.select_related("user").order_by("id"),
        "goals": Profile.GOAL_CHOICES,
        "food_categories": Food.CATEGORY_CHOICES,
        "user_form": user_form or AddUserForm(),
        "food_form": food_form or FoodForm(),
        "period": period,
        "user_type": user_type,
        "report": get_report(period, user_type),
    })


# The admin page: users, waiting dietitians, foods and reports.
@login_required
def admin_dashboard(request):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    return show_admin_page(request)


# Create a user account with a temporary password (admin only).
@login_required
def add_user(request):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    if request.method != "POST":
        return back_to_admin("users")
    form = AddUserForm(request.POST)
    if not form.is_valid():
        return show_admin_page(request, user_form=form)

    data = form.cleaned_data
    data["password"] = get_random_string(12)
    # An admin can only add normal users here, never another admin.
    user = create_account(data, "user")
    Profile.objects.create(
        user=user, primary_goal=data["goal"], dietitian=data["dietitian"]
    )
    messages.success(
        request,
        f"{user.email} was added. Temporary password: {data['password']} "
        "(it is shown only once, so copy it now).",
        extra_tags="users",
    )
    return back_to_admin("users")


# Make a user inactive, or active again. An inactive user cannot log in,
# but the meals and habits are kept (admin only).
@login_required
@require_POST
def change_user_status(request, user_id):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    user = get_object_or_404(User, id=user_id, role="user")
    user.is_active = request.POST.get("action") == "restore"
    user.save()
    return back_to_admin("users")


# Give a user a dietitian, or remove the dietitian again (admin only).
@login_required
@require_POST
def assign_dietitian(request, user_id):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    user = get_object_or_404(User, id=user_id, role="user")
    # A user who never opened the profile setup has no profile yet.
    profile, created = Profile.objects.get_or_create(user=user)
    form = AssignDietitianForm(request.POST, instance=profile)
    if form.is_valid():
        form.save()
    return back_to_admin("users")


# Approve or reject one waiting dietitian (admin only).
@login_required
@require_POST
def review_dietitian(request, dietitian_id):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    dietitian = get_object_or_404(DietitianProfile, id=dietitian_id, status="pending")
    decision = request.POST.get("decision")
    if decision in ["approved", "rejected"]:
        dietitian.status = decision
        dietitian.save()
        messages.success(
            request, f"{dietitian.user.email} was {decision}.", extra_tags="dietitians"
        )
    return back_to_admin("dietitians")


# Add a food to the food database (admin only).
@login_required
def add_food(request):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    if request.method != "POST":
        return back_to_admin("food")
    form = FoodForm(request.POST)
    if not form.is_valid():
        return show_admin_page(request, food_form=form)
    food = form.save(commit=False)
    food.image = FOOD_IMAGES[food.category]
    food.save()
    messages.success(request, f"{food.name} was added.", extra_tags="food")
    return back_to_admin("food")


# Delete a food. A food that is used in logged meals is kept (admin only).
@login_required
@require_POST
def delete_food(request, food_id):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    food = get_object_or_404(Food, id=food_id)
    if MealItem.objects.filter(food=food).exists():
        text = f"{food.name} cannot be deleted, because users have logged it in their meals."
    else:
        food.delete()
        text = f"{food.name} was deleted."
    messages.info(request, text, extra_tags="food")
    return back_to_admin("food")
