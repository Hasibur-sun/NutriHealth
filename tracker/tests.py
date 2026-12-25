import shutil
import tempfile
from datetime import date, datetime, timedelta

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from .clients import get_client_info, get_review_queue, get_weight_history, search_clients
from .habits import get_sleep_summary, get_water_summary, get_weight_summary
from .models import (
    CalorieLimit,
    DietitianProfile,
    FavoriteFood,
    Food,
    Meal,
    MealItem,
    MealPlan,
    MealPlanItem,
    Message,
    Notification,
    Profile,
    Recipe,
    SleepEntry,
    User,
    WaterEntry,
    WeightEntry,
)
from .nutrition import get_daily_calories, get_day_summary, get_targets
from .reports import get_report
from .search import PAGES

PASSWORD = "Green-Salad-42"


# Helper functions that all the test classes below share.
class AccountTestCase(TestCase):

    # Create an account for a test.
    def make_user(self, email, role):
        return User.objects.create_user(
            username=email, email=email, password=PASSWORD, role=role
        )

    # Create a dietitian with the given approval status.
    def make_dietitian(self, email, status):
        user = self.make_user(email, "dietitian")
        return DietitianProfile.objects.create(
            user=user, registration_number="RD-1", status=status
        )

    # Create a user who has finished the profile setup.
    def make_finished_user(self, email):
        user = self.make_user(email, "user")
        Profile.objects.create(
            user=user, date_of_birth=date(2000, 1, 1), sex="female", height_cm=160,
            weight_kg=55, activity_level="light", eating_style="vegan",
            meals_per_day="3", primary_goal="maintain",
        )
        return user

    # Send the login form.
    def send_login(self, email, password=PASSWORD, **extra):
        data = {"email": email, "password": password, "role": "user", **extra}
        return self.client.post(reverse("login"), data)

    # Send the registration form.
    def send_register(self, account_type, **changes):
        data = {
            "account-type": account_type, "full_name": "Test Person",
            "email": "New@Example.com", "password": PASSWORD,
            "confirm_password": PASSWORD, "terms": "on", "professional_id": "RD-9",
        }
        data.update(changes)
        return self.client.post(reverse("register"), data)


# Tests for creating accounts.
class RegistrationTests(AccountTestCase):

    def test_user_registers_and_starts_profile_setup(self):
        self.assertRedirects(self.send_register("user"), reverse("profile_step_1"))
        user = User.objects.get(email="new@example.com")
        self.assertEqual(user.role, "user")
        self.assertEqual(user.get_full_name(), "Test Person")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotEqual(user.password, PASSWORD)

    def test_nobody_can_register_as_admin(self):
        self.send_register("admin", role="admin", is_superuser="on")
        user = User.objects.get(email="new@example.com")
        self.assertEqual(user.role, "user")
        self.assertFalse(user.is_superuser)

    def test_bad_registrations_are_rejected(self):
        self.make_user("used@example.com", "user")
        bad_changes = [
            {"email": "USED@example.com"},
            {"password": "12345678", "confirm_password": "12345678"},
            {"confirm_password": "different"},
            {"terms": ""},
        ]
        for changes in bad_changes:
            for account_type in ["user", "dietitian"]:
                response = self.send_register(account_type, **changes)
                self.assertContains(response, "application-message")
        self.assertEqual(User.objects.count(), 1)

    def test_dietitian_must_wait_for_approval(self):
        self.assertRedirects(self.send_register("dietitian"), reverse("application_status"))
        self.assertRedirects(self.send_login("new@example.com"), reverse("application_status"))
        self.assertNotIn("_auth_user_id", self.client.session)

        DietitianProfile.objects.update(status="approved")
        self.assertRedirects(self.send_login("new@example.com"), reverse("dietitian_dashboard"))


# Tests for login, logout and page access.
class LoginTests(AccountTestCase):

    def test_rejected_dietitian_cannot_log_in(self):
        self.make_dietitian("no@example.com", "rejected")
        self.assertContains(self.send_login("no@example.com"), "was not approved")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_dietitian_loses_access_when_no_longer_approved(self):
        self.make_dietitian("d@example.com", "approved")
        self.send_login("d@example.com")
        DietitianProfile.objects.update(status="rejected")
        response = self.client.get(reverse("dietitian_dashboard"), follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_role_comes_from_database_not_login_selector(self):
        self.make_finished_user("u@example.com")
        self.assertRedirects(self.send_login("u@example.com", role="admin"), reverse("overview"))

    def test_admin_goes_to_admin_dashboard(self):
        self.make_user("a@example.com", "admin")
        self.assertRedirects(self.send_login("a@example.com"), reverse("admin_dashboard"))

    def test_wrong_password_shows_error(self):
        self.make_user("u@example.com", "user")
        self.assertContains(self.send_login("u@example.com", "wrong"), "not correct")

    def test_remember_me(self):
        self.make_finished_user("u@example.com")
        self.send_login("u@example.com")
        self.assertTrue(self.client.session.get_expire_at_browser_close())
        self.client.post(reverse("logout"))
        self.send_login("u@example.com", remember="on")
        self.assertFalse(self.client.session.get_expire_at_browser_close())

    def test_logout(self):
        self.make_finished_user("u@example.com")
        self.send_login("u@example.com")
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
        response = self.client.get(reverse("overview"))
        self.assertRedirects(response, reverse("login") + "?next=/overview/")

    def test_each_role_only_opens_its_own_pages(self):
        self.make_finished_user("u@example.com")
        self.make_dietitian("d@example.com", "approved")
        self.make_user("a@example.com", "admin")
        own_page = {
            "u@example.com": "overview",
            "d@example.com": "dietitian_dashboard",
            "a@example.com": "admin_dashboard",
        }
        for email, own in own_page.items():
            self.send_login(email)
            for page in own_page.values():
                response = self.client.get(reverse(page))
                if page == own:
                    self.assertEqual(response.status_code, 200)
                else:
                    self.assertRedirects(response, reverse(own))
            self.client.post(reverse("logout"))


# Tests for the profile setup and dietitian approval.
class ProfileAndApprovalTests(AccountTestCase):

    def test_profile_setup_saves_all_three_steps(self):
        self.send_register("user")
        response = self.client.post(reverse("profile_step_1"), {
            "date_of_birth": "2001-05-20", "sex": "male", "height_cm": "175.5", "weight_kg": "70",
        })
        self.assertRedirects(response, reverse("profile_step_2"))
        response = self.client.post(reverse("profile_step_2"), {
            "activity_level": "moderate", "eating_style": "omnivore", "meals_per_day": "3",
        })
        self.assertRedirects(response, reverse("profile_step_3"))
        response = self.client.post(reverse("profile_step_3"), {
            "primary_goal": "maintain", "focus_water": "on",
        })
        self.assertRedirects(response, reverse("overview"))

        profile = Profile.objects.get()
        self.assertEqual(str(profile.height_cm), "175.5")
        self.assertTrue(profile.focus_water)
        self.assertFalse(profile.focus_track_meals)
        # The saved answers are shown when the user goes back.
        self.assertContains(self.client.get(reverse("profile_step_1")), 'value="2001-05-20"')
        self.assertContains(self.client.get(reverse("profile_step_1")), 'value="175.5"')

    def test_bad_profile_answers_are_rejected(self):
        self.send_register("user")
        good = {"date_of_birth": "2001-05-20", "sex": "male", "height_cm": "175", "weight_kg": "70"}
        for changes in [{"date_of_birth": "2999-01-01"}, {"date_of_birth": "0001-01-01"}, {"height_cm": "999"},
                        {"height_cm": "1"}, {"weight_kg": "1"}, {"weight_kg": ""}, {"sex": "x"}]:
            response = self.client.post(reverse("profile_step_1"), {**good, **changes})
            self.assertContains(response, "application-message")

    def test_save_and_exit_keeps_answers_and_login_continues(self):
        self.send_register("user")
        response = self.client.post(reverse("profile_step_1"), {
            "height_cm": "160", "date_of_birth": "", "weight_kg": "", "save_and_exit": "",
        })
        self.assertRedirects(response, reverse("home"))
        self.assertEqual(Profile.objects.get().height_cm, 160)
        self.client.post(reverse("logout"))
        self.assertRedirects(self.send_login("new@example.com"), reverse("profile_step_1"))

    def test_only_admin_can_approve(self):
        dietitian = self.make_dietitian("d@example.com", "pending")
        self.make_finished_user("u@example.com")
        self.make_user("a@example.com", "admin")
        url = reverse("review_dietitian", args=[dietitian.id])

        self.client.post(url, {"decision": "approved"})
        self.send_login("u@example.com")
        self.client.post(url, {"decision": "approved"})
        dietitian.refresh_from_db()
        self.assertEqual(dietitian.status, "pending")

        self.client.post(reverse("logout"))
        self.send_login("a@example.com")
        self.client.post(url, {"decision": "approved"})
        dietitian.refresh_from_db()
        self.assertEqual(dietitian.status, "approved")
        self.assertContains(self.client.get(reverse("admin_dashboard")), "No pending requests.")

    # Send the "Apply for dietitian access" form.
    def send_application(self, email, specialty="Sports"):
        return self.client.post(reverse("apply_dietitian"), {
            "specialty": specialty, "experience": "4", "email": email, "institution": "DU",
        })

    def test_waiting_dietitian_can_save_own_details(self):
        self.send_register("dietitian")
        self.assertContains(self.send_application("New@example.com"), "Thank you")
        profile = DietitianProfile.objects.get()
        self.assertEqual((profile.specialty, profile.experience_years), ("Sports", 4))
        # It also works from another browser after logging in there.
        self.client = Client()
        self.send_login("new@example.com")
        self.send_application("new@example.com", "Clinical")
        profile.refresh_from_db()
        self.assertEqual(profile.specialty, "Clinical")

    def test_nobody_else_can_save_details(self):
        dietitian = self.make_dietitian("d@example.com", "pending")
        # A visitor, a wrong password, another dietitian and a normal user.
        self.assertContains(self.send_application("d@example.com"), "Nothing was saved")
        self.send_login("d@example.com", "wrong")
        self.assertContains(self.send_application("d@example.com"), "Nothing was saved")
        self.send_register("dietitian")
        self.assertContains(self.send_application("d@example.com"), "Nothing was saved")
        self.make_finished_user("u@example.com")
        self.send_login("u@example.com")
        self.assertContains(self.send_application("d@example.com"), "Nothing was saved")
        dietitian.refresh_from_db()
        self.assertEqual(dietitian.specialty, "")
        self.assertFalse(DietitianProfile.objects.exclude(specialty="").exists())

    def test_details_cannot_change_after_the_decision(self):
        self.send_register("dietitian")
        for status in ["approved", "rejected"]:
            DietitianProfile.objects.update(status=status)
            self.assertContains(self.send_application("new@example.com"), "Nothing was saved")

    def test_status_page_is_only_for_waiting_and_approved_dietitians(self):
        status_page = reverse("application_status")
        self.assertRedirects(self.client.get(status_page), reverse("login"))
        self.send_register("dietitian")
        self.assertNotContains(self.client.get(status_page), "certificates")
        DietitianProfile.objects.update(status="rejected")
        self.assertRedirects(self.client.get(status_page), reverse("login"))
        self.assertContains(self.send_login("new@example.com"), "was not approved")
        self.assertNotContains(self.send_login("new@example.com", "wrong"), "was not approved")
        # A normal user goes back to the own start page.
        self.make_finished_user("u@example.com")
        self.send_login("u@example.com")
        response = self.client.get(status_page, follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse("overview"))

    def test_setup_weight_is_the_first_weight_entry(self):
        self.send_register("user")
        self.client.post(reverse("profile_step_1"), {"height_cm": "160", "save_and_exit": ""})
        self.assertEqual(WeightEntry.objects.count(), 0)
        answers = {"date_of_birth": "2001-05-20", "sex": "male", "height_cm": "175", "weight_kg": "70"}
        self.client.post(reverse("profile_step_1"), answers)
        entry = WeightEntry.objects.get()
        self.assertEqual((entry.date, entry.weight_kg), (timezone.localdate(), 70))
        # Going back without changing the weight does not touch the history.
        WeightEntry.objects.update(weight_kg=71)
        self.client.post(reverse("profile_step_1"), answers)
        self.assertEqual(WeightEntry.objects.get().weight_kg, 71)

    def test_status_page_shows_approval(self):
        self.send_register("dietitian")
        self.assertContains(self.client.get(reverse("application_status")), "Awaiting Verification")
        DietitianProfile.objects.update(status="approved")
        self.assertContains(self.client.get(reverse("application_status")), "verified!")


# Tests for adding, viewing, editing and deleting meals, and for the totals.
class MealTests(AccountTestCase):

    # Log in a finished user and find two foods before each test.
    def setUp(self):
        self.user = self.make_finished_user("u@example.com")
        self.client.force_login(self.user)
        self.rice = Food.objects.get(name="Steamed white rice")
        self.egg = Food.objects.get(name="Boiled egg")

    # Save a meal directly in the database.
    def make_meal(self, user, food, servings, eaten_at=None):
        meal = Meal.objects.create(
            user=user, meal_type="lunch", eaten_at=eaten_at or timezone.now()
        )
        MealItem.objects.create(meal=meal, food=food, servings=servings)
        return meal

    def test_add_meal_and_see_totals(self):
        response = self.client.post(reverse("meals"), {
            "meal_type": "dinner", f"food_{self.rice.id}": "2", f"food_{self.egg.id}": "1",
        })
        self.assertRedirects(response, reverse("meals") + "#logged-meals", fetch_redirect_response=False)
        self.assertEqual(Meal.objects.get().user, self.user)

        summary = get_day_summary(self.user, timezone.localdate())
        self.assertEqual(summary["totals"]["calories"], 130 * 2 + 78)
        self.assertEqual(str(summary["totals"]["protein"]), "11.7")
        self.assertContains(self.client.get(reverse("meals")), "Steamed white rice, Boiled egg")
        self.assertContains(self.client.get(reverse("overview")), 'data-calorie-consumed="338"')

    def test_bad_meals_are_not_saved(self):
        food = f"food_{self.rice.id}"
        bad_forms = [
            {"meal_type": "lunch"},
            {"meal_type": "brunch", food: "1"},
            {"meal_type": "lunch", food: "0"},
            {"meal_type": "lunch", food: "-1"},
            {"meal_type": "lunch", food: "100"},
            {"meal_type": "lunch", food: "abc"},
            {"meal_type": "lunch", "food_9999": "1"},
        ]
        for data in bad_forms:
            response = self.client.post(reverse("meals"), data, follow=True)
            self.assertContains(response, "Not saved")
        self.assertContains(self.client.post(reverse("meals"), bad_forms[0], follow=True), "Choose at least one food")
        self.assertEqual(Meal.objects.count(), 0)

    def test_edit_meal(self):
        meal = self.make_meal(self.user, self.rice, 1)
        old_time = meal.eaten_at
        url = reverse("edit_meal", args=[meal.id])
        self.assertContains(self.client.get(url), f'{{"{self.rice.id}": 1}}')

        # An edit without foods must not empty the meal.
        self.client.post(url, {"meal_type": "snack"})
        self.assertEqual(meal.mealitem_set.count(), 1)

        self.client.post(url, {"meal_type": "snack", f"food_{self.egg.id}": "3"})
        meal.refresh_from_db()
        self.assertEqual(meal.meal_type, "snack")
        self.assertEqual(meal.eaten_at, old_time)
        self.assertEqual(meal.mealitem_set.get().food, self.egg)
        self.assertEqual(Meal.objects.count(), 1)

    def test_delete_meal(self):
        meal = self.make_meal(self.user, self.rice, 1)
        url = reverse("delete_meal", args=[meal.id])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertEqual(Meal.objects.count(), 0)

    def test_users_only_reach_their_own_meals(self):
        other = self.make_finished_user("other@example.com")
        meal = self.make_meal(other, self.rice, 5)
        edit_url = reverse("edit_meal", args=[meal.id])
        self.assertEqual(self.client.get(edit_url).status_code, 404)
        data = {"meal_type": "snack", f"food_{self.egg.id}": "1"}
        self.assertEqual(self.client.post(edit_url, data).status_code, 404)
        self.assertEqual(self.client.post(reverse("delete_meal", args=[meal.id])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("meals")), "5 servings")
        self.assertEqual(get_day_summary(self.user, timezone.localdate())["totals"]["calories"], 0)

    def test_other_roles_cannot_open_meals(self):
        self.client.force_login(self.make_user("a@example.com", "admin"))
        self.assertRedirects(self.client.get(reverse("meals")), reverse("admin_dashboard"))
        self.client.logout()
        self.assertRedirects(self.client.get(reverse("meals")), reverse("login") + "?next=/meals/")

    def test_daily_calories_use_local_days(self):
        today = timezone.localdate()
        # 00:30 today in Dhaka is still yesterday in UTC.
        early = timezone.make_aware(datetime(today.year, today.month, today.day, 0, 30))
        self.make_meal(self.user, self.rice, 1, early)
        self.make_meal(self.user, self.egg, 1, early - timedelta(days=1))
        self.make_meal(self.user, self.egg, 1, early - timedelta(days=40))
        days = get_daily_calories(self.user)
        self.assertEqual(len(days), 30)
        self.assertEqual([days[-1]["date"], days[-1]["calories"]], [str(today), 130])
        self.assertEqual(days[-2]["calories"], 78)
        self.assertEqual(sum(day["calories"] for day in days), 208)

    def test_targets_formula(self):
        profile = self.user.profile
        profile.refresh_from_db()
        today = timezone.localdate()
        profile.date_of_birth = today.replace(year=today.year - 30, day=1)
        # 10*55 + 6.25*160 - 5*30 - 161 = 1239, times 1.375 = 1703.6
        self.assertEqual(get_targets(profile)["calories"], 1700)
        profile.weight_kg = 30
        profile.primary_goal = "lose-weight"
        self.assertEqual(get_targets(profile)["calories"], 1200)


# Tests for saving and showing water, sleep and weight by date.
class HabitTests(AccountTestCase):

    def test_user_can_only_delete_own_water(self):
        user = self.make_finished_user("water1@test.com")
        other = self.make_finished_user("water2@test.com")
        day = timezone.localdate() - timedelta(days=3)
        drunk_at = timezone.make_aware(datetime(day.year, day.month, day.day, 9, 0))
        own = WaterEntry.objects.create(user=user, amount_ml=250, drunk_at=drunk_at)
        foreign = WaterEntry.objects.create(user=other, amount_ml=300, drunk_at=drunk_at)
        self.client.force_login(user)
        address = reverse("delete_water", args=[own.id])
        page = self.client.get(reverse("habits"), {"date": day})
        self.assertContains(page, address)
        self.assertContains(page, "Delete this entry?")
        # Opening the address does not delete anything.
        self.assertEqual(self.client.get(address).status_code, 405)
        response = self.client.post(reverse("delete_water", args=[foreign.id]))
        self.assertEqual(response.status_code, 404)
        response = self.client.post(address)
        self.assertRedirects(response, f"{reverse('habits')}?date={day}#hydration")
        self.assertEqual(list(WaterEntry.objects.all()), [foreign])

    # Log in a finished user before each test.
    def setUp(self):
        self.user = self.make_finished_user("u@example.com")
        self.client.force_login(self.user)
        self.today = timezone.localdate()
        self.yesterday = self.today - timedelta(days=1)

    # Send one of the habit forms and return the habits page after it.
    def send(self, url_name, **data):
        return self.client.post(reverse(url_name), data, follow=True)

    def test_water_is_saved_on_the_chosen_day(self):
        self.send("add_water", amount_ml="250", time="00:00", day=str(self.today))
        self.send("add_water", amount_ml="500", day=str(self.today))
        self.send("add_water", amount_ml="2500", time="23:50", day=str(self.yesterday))
        water = get_water_summary(self.user, self.today)
        self.assertEqual(water["total"], 750)
        self.assertEqual(water["litres"], "0.75")
        self.assertEqual(water["percent"], 30)
        self.assertEqual(water["week"], [False] * 5 + [True, False])
        page = self.client.get(reverse("habits"), {"date": str(self.yesterday)})
        self.assertContains(page, "11:50 PM")
        self.assertNotContains(page, "12:00 AM")

    def test_sleep_passes_midnight_and_is_replaced(self):
        self.send("save_sleep", bedtime="22:40", wake_time="06:00", day=str(self.today))
        page = self.client.get(reverse("habits"))
        self.assertContains(page, "7h 20m")
        self.assertContains(page, "On target")
        self.send("save_sleep", bedtime="00:30", wake_time="08:35", day=str(self.today))
        self.assertEqual(SleepEntry.objects.get().get_minutes(), 485)
        self.assertEqual(get_sleep_summary(self.user, self.today)["last_night"]["status"], "Goal reached")
        self.assertIsNone(get_sleep_summary(self.user, self.yesterday)["last_night"])

    def test_sleep_goal(self):
        self.send("save_sleep_goal", sleep_goal_hours="7")
        self.assertContains(self.client.get(reverse("habits")), "GOAL: 7 HOURS")

    def test_weight_by_date_and_change(self):
        self.send("save_weight", weight_kg="60.5", date=str(self.yesterday))
        self.send("save_weight", weight_kg="60.0", date=str(self.today))
        self.send("save_weight", weight_kg="59.8", date=str(self.today))
        self.assertEqual(WeightEntry.objects.count(), 2)
        self.assertEqual(get_weight_summary(self.user, self.today)["change"], "−0.7 kg")
        self.assertEqual(str(get_weight_summary(self.user, self.yesterday)["latest"].weight_kg), "60.5")
        # An older weight must not replace the newest one in the profile.
        self.send("save_weight", weight_kg="70", date=str(self.today - timedelta(days=5)))
        self.assertEqual(str(Profile.objects.get().weight_kg), "59.8")

    def test_weight_chart_stays_inside_the_picture(self):
        for days_ago, weight in enumerate(["60", "95.5", "61.2", "300"]):
            WeightEntry.objects.create(
                user=self.user, weight_kg=weight, date=self.today - timedelta(days=days_ago)
            )
        points = get_weight_summary(self.user, self.today)["chart"]["points"]
        self.assertEqual([point["x"] for point in points], [362, 460, 558, 656])
        for point in points:
            self.assertTrue(30 <= point["y"] <= 195)

    def test_bad_entries_are_not_saved(self):
        tomorrow = str(self.today + timedelta(days=1))
        bad_entries = [
            ("add_water", {"amount_ml": "0"}),
            ("add_water", {"amount_ml": "5001"}),
            ("add_water", {"amount_ml": "abc"}),
            ("add_water", {"amount_ml": "250", "time": "23:59"}),
            ("save_sleep", {"bedtime": "22:00", "wake_time": "22:00"}),
            ("save_sleep", {"bedtime": "25:00", "wake_time": "06:00"}),
            ("save_sleep_goal", {"sleep_goal_hours": "0"}),
            ("save_weight", {"weight_kg": "0", "date": str(self.today)}),
            ("save_weight", {"weight_kg": "19", "date": str(self.today)}),
            ("save_weight", {"weight_kg": "60", "date": tomorrow}),
            ("save_weight", {"weight_kg": "60", "date": "0001-01-01"}),
        ]
        for url_name, data in bad_entries:
            self.assertContains(self.send(url_name, **data), "Not saved")
        self.assertFalse(WaterEntry.objects.exists() or SleepEntry.objects.exists())
        self.assertFalse(WeightEntry.objects.exists())
        self.assertEqual(Profile.objects.get().sleep_goal_hours, 8)

    def test_wrong_dates_show_today(self):
        for text in ["abc", "2026-02-31", "0001-01-01", "9999-12-31", ""]:
            page = self.client.get(reverse("habits"), {"date": text})
            self.assertContains(page, "· TODAY ·")

    def test_users_only_see_their_own_habits(self):
        other = self.make_finished_user("other@example.com")
        WaterEntry.objects.create(user=other, amount_ml=777, drunk_at=timezone.now())
        WeightEntry.objects.create(user=other, weight_kg=99, date=self.today)
        page = self.client.get(reverse("habits"))
        self.assertNotContains(page, "777")
        self.assertNotContains(page, "99.0")

    def test_other_roles_cannot_use_habits(self):
        self.client.force_login(self.make_user("a@example.com", "admin"))
        self.assertRedirects(self.client.get(reverse("habits")), reverse("admin_dashboard"))
        for url_name in ["add_water", "save_sleep", "save_sleep_goal", "save_weight"]:
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 405)
            self.assertRedirects(self.client.post(reverse(url_name)), reverse("admin_dashboard"))

    def test_overview_shows_habits(self):
        self.send("add_water", amount_ml="2500")
        self.send("save_sleep", bedtime="23:00", wake_time="06:00")
        page = self.client.get(reverse("overview"))
        self.assertContains(page, "7h 00m")
        self.assertContains(page, "2 <small>/ 3</small>")


# Tests for the dietitian workspace: clients, meal logs and calorie limits.
class DietitianTests(AccountTestCase):

    # Two dietitians, each with one client.
    def setUp(self):
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.other_dietitian = self.make_dietitian("d2@test.com", "approved").user
        self.my_client = self.make_client("mine@test.com", self.dietitian)
        self.other_client = self.make_client("other@test.com", self.other_dietitian)
        self.today = timezone.localdate()
        self.client.force_login(self.dietitian)

    # Create a finished user who is assigned to a dietitian.
    def make_client(self, email, dietitian):
        user = self.make_finished_user(email)
        user.profile.dietitian = dietitian
        user.profile.save()
        return user

    # Log one meal of 400 kcal.
    def make_meal(self, user, name="Rice bowl", eaten_at=None):
        food, created = Food.objects.get_or_create(
            name=name, defaults={
                "category": "grains", "serving": "1 bowl", "calories": 400,
                "protein": 10, "carbs": 70, "fat": 5,
            }
        )
        meal = Meal.objects.create(
            user=user, meal_type="lunch", eaten_at=eaten_at or timezone.now()
        )
        MealItem.objects.create(meal=meal, food=food, servings=1)

    # Send the calorie limit form.
    def send_limit(self, client, day, calories):
        return self.client.post(
            reverse("save_calorie_limit", args=[client.id]),
            {"limit-date": day, "limit-calories": calories},
        )

    def test_dietitian_sees_only_own_clients(self):
        self.assertContains(self.client.get(reverse("dietitian_dashboard")), "mine@test.com")
        response = self.client.get(reverse("clients"))
        self.assertContains(response, "mine@test.com")
        self.assertNotContains(response, "other@test.com")
        # The page of another dietitian's client cannot be opened by changing the URL.
        own = self.client.get(reverse("client_details", args=[self.my_client.id]))
        other = self.client.get(reverse("client_details", args=[self.other_client.id]))
        self.assertEqual(own.status_code, 200)
        self.assertEqual(other.status_code, 404)

    def test_limit_of_other_client_cannot_be_saved(self):
        response = self.send_limit(self.other_client, self.today, 1500)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(CalorieLimit.objects.count(), 0)

    def test_other_roles_cannot_use_the_workspace(self):
        urls = [
            reverse("dietitian_dashboard"), reverse("clients"),
            reverse("client_details", args=[self.my_client.id]),
        ]
        waiting = self.make_dietitian("wait@test.com", "pending").user
        admin = self.make_user("admin@test.com", "admin")
        for user in [self.my_client, waiting, admin]:
            self.client.force_login(user)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 302)
            self.assertEqual(self.send_limit(self.my_client, self.today, 1500).status_code, 302)
        self.client.logout()
        for url in urls:
            self.assertIn(reverse("login"), self.client.get(url).url)
        self.assertEqual(CalorieLimit.objects.count(), 0)

    def test_search(self):
        self.my_client.first_name = "Nusrat"
        self.my_client.save()
        info = [get_client_info(self.my_client.profile)]
        self.assertEqual(len(search_clients(info, " nus ")), 1)
        self.assertEqual(len(search_clients(info, info[0]["number"])), 1)
        self.assertEqual(len(search_clients(info, "arif")), 0)
        response = self.client.get(reverse("clients") + "?q=arif")
        self.assertContains(response, "No clients match your search.")

    def test_meal_logs_by_date(self):
        yesterday = timezone.now() - timedelta(days=1)
        self.make_meal(self.my_client, "Rice bowl")
        self.make_meal(self.my_client, "Fish soup", yesterday)
        self.make_meal(self.other_client, "Secret cake")
        url = reverse("client_details", args=[self.my_client.id])
        response = self.client.get(url)
        self.assertContains(response, "Rice bowl")
        self.assertNotContains(response, "Fish soup")
        self.assertNotContains(response, "Secret cake")
        response = self.client.get(f"{url}?date={self.today - timedelta(days=1)}")
        self.assertContains(response, "Fish soup")
        self.assertContains(response, "400 kcal in total")
        self.assertEqual(self.client.get(url + "?date=wrong").context["day"], self.today)

    def test_limit_is_saved_replaced_and_seen_by_the_client(self):
        self.send_limit(self.my_client, self.today, 1500)
        response = self.send_limit(self.my_client, self.today, 1800)
        self.assertEqual(CalorieLimit.objects.get().calories, 1800)
        self.assertContains(self.client.get(response.url), "Recorded limit: 1,800 kcal")

        self.client.force_login(self.my_client)
        self.assertContains(
            self.client.get(reverse("overview")), "of 1,800 kcal dietitian limit"
        )
        self.assertContains(self.client.get(reverse("meals")), "Dietitian limit")
        # Another user still sees the calculated target.
        self.client.force_login(self.other_client)
        self.assertNotContains(self.client.get(reverse("overview")), "kcal dietitian limit</p>")

    def test_limit_changes_only_its_own_date(self):
        yesterday = self.today - timedelta(days=1)
        normal = get_targets(self.my_client.profile)["calories"]
        self.send_limit(self.my_client, yesterday, 1300)
        self.assertEqual(get_day_summary(self.my_client, self.today)["targets"]["calories"], normal)
        self.assertEqual(get_day_summary(self.my_client, yesterday)["targets"]["calories"], 1300)
        days = get_daily_calories(self.my_client)
        self.assertEqual([days[-2]["target"], days[-1]["target"]], [1300, normal])

    def test_bad_limits_are_not_saved(self):
        for day, calories in [
            (self.today, 0), (self.today, 10001), (self.today, "abc"),
            ("wrong", 1500), ("1990-01-01", 1500), ("", ""),
        ]:
            response = self.send_limit(self.my_client, day, calories)
            page = self.client.get(response.url)
            self.assertContains(page, 'data-state="error"')
        self.assertEqual(CalorieLimit.objects.count(), 0)

    def test_future_and_very_small_limits_work(self):
        tomorrow = self.today + timedelta(days=1)
        response = self.send_limit(self.my_client, tomorrow, 1700)
        self.assertIn(str(tomorrow), response.url)
        self.send_limit(self.my_client, self.today, 1)
        self.client.force_login(self.my_client)
        self.assertEqual(self.client.get(reverse("overview")).status_code, 200)

    def test_weight_history(self):
        self.assertIsNone(get_weight_history(self.my_client))
        # Try 1 to 6 weights: the chart shows at most 4, and all are inside it.
        for number, weight in enumerate([60, 80, 61.3, 55, 55.1, 90]):
            WeightEntry.objects.create(
                user=self.my_client, date=date(2026, 1, 1 + number * number), weight_kg=weight
            )
            history = get_weight_history(self.my_client)
            self.assertEqual(len(history["graph"]["points"]), min(number + 1, 4))
            axis = history["graph"]["axis"]
            shown = [float(point["entry"].weight_kg) for point in history["graph"]["points"]]
            self.assertTrue(axis[-1] <= min(shown) and max(shown) <= axis[0])
        self.assertEqual(history["change"], "+30.0 kg")

    def test_review_queue(self):
        clients = [get_client_info(self.my_client.profile)]
        self.assertEqual(get_review_queue(clients)[0]["reason"], "No calorie limit today")
        self.send_limit(self.my_client, self.today, 400)
        self.make_meal(self.my_client)
        self.assertEqual(get_review_queue(clients), [])
        self.send_limit(self.my_client, self.today, 399)
        self.assertEqual(get_review_queue(clients)[0]["reason"], "Over today's limit")

    def test_client_without_finished_profile(self):
        user = self.make_user("new@test.com", "user")
        Profile.objects.create(user=user, dietitian=self.dietitian)
        self.assertContains(self.client.get(reverse("clients")), "Not reported")
        response = self.client.get(reverse("client_details", args=[user.id]))
        self.assertEqual(response.status_code, 200)

    def test_only_admin_can_assign_an_approved_dietitian(self):
        user = self.make_user("new@test.com", "user")
        waiting = self.make_dietitian("wait@test.com", "pending").user
        url = reverse("assign_dietitian", args=[user.id])

        self.client.post(url, {"dietitian": self.dietitian.id})
        self.assertFalse(Profile.objects.filter(user=user).exists())

        self.client.force_login(self.make_user("admin@test.com", "admin"))
        self.client.post(url, {"dietitian": self.dietitian.id})
        self.assertEqual(Profile.objects.get(user=user).dietitian, self.dietitian)
        self.assertContains(self.client.get(reverse("admin_dashboard")), "new@test.com")
        # A waiting dietitian or a normal user cannot be assigned.
        for wrong in [waiting.id, self.my_client.id, "abc"]:
            self.client.post(url, {"dietitian": wrong})
            self.assertEqual(Profile.objects.get(user=user).dietitian, self.dietitian)
        # An empty choice means "Unassigned".
        self.client.post(url, {"dietitian": ""})
        self.assertIsNone(Profile.objects.get(user=user).dietitian)


# Tests for the 7-day meal plans.
class MealPlanTests(AccountTestCase):

    # One dietitian with one client, and another user without a dietitian.
    def setUp(self):
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.my_client = self.make_finished_user("mine@test.com")
        self.my_client.profile.dietitian = self.dietitian
        self.my_client.profile.save()
        self.other_user = self.make_finished_user("other@test.com")
        self.today = timezone.localdate()
        self.oats = Recipe.objects.get(title="Berry oats with almond milk")
        self.curry = Recipe.objects.get(title="Chicken curry with rice")
        self.builder_url = reverse("plan_builder", args=[self.my_client.id])
        self.client.force_login(self.dietitian)

    # Send the plan form with oats for breakfast on the given days.
    def send_plan(self, action, start_date=None, days=range(1, 8), **extra):
        data = {"action": action, "start_date": start_date or self.today, "notes": "Drink water"}
        for day in days:
            data[f"d{day}-breakfast"] = [self.oats.id]
        data.update(extra)
        return self.client.post(self.builder_url, data)

    # Publish a plan directly in the database.
    def make_plan(self, client, start_date, status="published"):
        plan = MealPlan.objects.create(client=client, start_date=start_date, status=status)
        MealPlanItem.objects.create(
            plan=plan, day_number=1, meal_type="breakfast", recipe=self.oats
        )
        return plan

    def test_client_sees_published_plan(self):
        response = self.send_plan("publish", **{"d2-lunch": [self.curry.id]})
        self.assertContains(self.client.get(response.url), "Published")
        self.assertEqual(MealPlanItem.objects.count(), 8)

        self.client.force_login(self.my_client)
        page = self.client.get(reverse("meal_plans"))
        self.assertContains(page, "Berry oats with almond milk")
        self.assertContains(page, "Drink water")
        self.assertEqual(page.context["menu"]["calories"], 250)
        page = self.client.get(reverse("meal_plans") + "?day=2")
        self.assertEqual(page.context["menu"]["calories"], 560)
        # (250 * 7 + 310) / 7 is about 294.
        self.assertEqual(page.context["average_calories"], 294)

    def test_draft_is_hidden_from_the_client(self):
        self.send_plan("draft", days=[1])
        plan = MealPlan.objects.get()
        self.assertEqual(plan.status, "draft")
        self.client.force_login(self.my_client)
        page = self.client.get(reverse("meal_plans"))
        self.assertIsNone(page.context["plan"])
        self.assertContains(page, "No plan yet")
        page = self.client.get(reverse("meal_plans") + f"?plan={plan.id}")
        self.assertEqual(page.status_code, 404)

    def test_publishing_needs_all_seven_days(self):
        page = self.send_plan("publish", days=[1, 2, 4, 5, 6, 7])
        self.assertContains(page, "Empty: day 3.")
        # The ticked recipes stay ticked.
        self.assertEqual(page.context["days"][0]["meals"][0]["chosen"], [self.oats.id])
        self.assertEqual(MealPlan.objects.count(), 0)

    def test_saving_again_changes_the_same_plan(self):
        self.send_plan("draft", days=[1])
        plan = MealPlan.objects.get()
        # Without the plan id, the existing plan is not replaced.
        page = self.send_plan("publish")
        self.assertContains(page, "already has a plan")
        self.send_plan("publish", plan_id=plan.id)
        plan.refresh_from_db()
        self.assertEqual(plan.status, "published")
        self.assertEqual(plan.mealplanitem_set.count(), 7)

    def test_start_date_of_a_saved_plan_cannot_change(self):
        self.send_plan("publish")
        plan = MealPlan.objects.get()
        next_week = self.today + timedelta(days=7)
        page = self.send_plan("publish", next_week, plan_id=plan.id)
        self.assertContains(page, "The start date of a saved plan cannot be changed.")
        self.assertEqual(MealPlan.objects.get().start_date, self.today)
        # A new plan for next week starts from an empty page for that date.
        page = self.client.get(self.builder_url, {"start": next_week})
        self.assertEqual(page.context["plan_id"], "")
        self.send_plan("publish", next_week, plan_id="")
        self.assertEqual(MealPlan.objects.count(), 2)

    def test_bad_plans_are_not_saved(self):
        for start_date in ["", "wrong", "1990-01-01", "9999-12-31"]:
            page = self.send_plan("draft", start_date or " ")
            self.assertTrue(page.context["errors"])
        self.assertEqual(MealPlan.objects.count(), 0)
        # A curry is not a breakfast, and recipe 9999 does not exist.
        self.send_plan("draft", days=[], **{"d1-breakfast": [self.curry.id, 9999, "abc"]})
        self.assertEqual(MealPlanItem.objects.count(), 0)

    def test_permissions(self):
        plan = self.make_plan(self.other_user, self.today)
        other_url = reverse("plan_builder", args=[self.other_user.id])
        self.assertEqual(self.client.get(other_url).status_code, 404)
        self.assertEqual(self.client.post(other_url, {"action": "draft"}).status_code, 404)
        for name in ["meal_plans", "recipes_guides"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

        self.client.force_login(self.my_client)
        page = self.client.get(reverse("meal_plans") + f"?plan={plan.id}")
        self.assertEqual(page.status_code, 404)
        for url in [self.builder_url, reverse("dietitian_meal_plans"), reverse("resources")]:
            self.assertEqual(self.client.get(url).status_code, 302)
        self.send_plan("publish")
        self.assertEqual(MealPlan.objects.count(), 1)

        self.client.logout()
        for name in ["meal_plans", "recipes_guides", "dietitian_meal_plans", "resources"]:
            self.assertIn(reverse("login"), self.client.get(reverse(name)).url)

    def test_current_plan_and_other_plans(self):
        old = self.make_plan(self.my_client, self.today - timedelta(days=7))
        first = self.make_plan(self.my_client, self.today - timedelta(days=6))
        newer = self.make_plan(self.my_client, self.today - timedelta(days=1))
        coming = self.make_plan(self.my_client, self.today + timedelta(days=3))
        self.client.force_login(self.my_client)
        page = self.client.get(reverse("meal_plans"))
        self.assertEqual(page.context["plan"], newer)
        self.assertEqual(page.context["day"]["number"], 2)
        rows = [(row["plan"], row["label"]) for row in page.context["other_plans"]]
        self.assertEqual(
            rows, [(coming, "Upcoming"), (first, "Archived"), (old, "Completed")]
        )
        # When no plan is running, the next one is shown.
        first.delete()
        newer.delete()
        page = self.client.get(reverse("meal_plans"))
        self.assertEqual(page.context["plan"], coming)

    def test_strange_addresses_do_not_crash(self):
        self.client.force_login(self.my_client)
        for query in ["?day=9", "?day=x", "?plan=x", "?recipes=x", "?recipes=quick"]:
            self.assertEqual(self.client.get(reverse("meal_plans") + query).status_code, 200)
        self.client.force_login(self.dietitian)
        self.assertEqual(self.client.get(self.builder_url + "?start=x&saved=yes").status_code, 200)

    def test_dietitian_pages_show_the_plan_status(self):
        page = self.client.get(reverse("clients"))
        self.assertContains(page, "Pending Plan")
        self.assertEqual(page.context["plan_count"], 0)
        self.send_plan("draft", days=[1])
        page = self.client.get(reverse("dietitian_meal_plans"))
        self.assertEqual([page.context["draft_count"], page.context["published_count"]], [1, 0])
        self.send_plan("publish", plan_id=MealPlan.objects.get().id)
        page = self.client.get(reverse("dietitian_meal_plans"))
        self.assertEqual([page.context["draft_count"], page.context["published_count"]], [0, 1])
        self.assertEqual(self.client.get(reverse("dietitian_dashboard")).context["plan_percent"], 100)
        self.assertNotContains(self.client.get(reverse("clients")), "Pending Plan\n")


# Uploaded test photos go to this folder, which is deleted after the tests.
TEST_MEDIA = tempfile.mkdtemp()


# Tests for the recipes.
@override_settings(MEDIA_ROOT=TEST_MEDIA)
class RecipeTests(AccountTestCase):

    # Create a dietitian and a user.
    def setUp(self):
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.user = self.make_finished_user("user@test.com")
        self.client.force_login(self.dietitian)

    # Delete the uploaded test photos.
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)

    # Send the recipe form.
    def send_recipe(self, file_name="soup.png", file_data=b"\x89PNG\r\n\x1a\n1234567", **changes):
        data = {
            "title": "Tomato soup", "category": "lunch", "ingredients": "Tomatoes: 4\nBasil",
            "instructions": "Cook the tomatoes.\n\nAdd the basil.", "serving": '1 "big" bowl',
            "calories": 150, "allergens": "None known",
            "photo": SimpleUploadedFile(file_name, file_data), **changes,
        }
        return self.client.post(reverse("resources"), data)

    def test_new_recipe_is_shown_to_users_and_in_the_builder(self):
        response = self.send_recipe()
        self.assertContains(self.client.get(response.url), "Recipe Uploaded")
        recipe = Recipe.objects.get(title="Tomato soup")
        self.assertEqual(recipe.dietitian, self.dietitian)
        self.assertEqual(recipe.serving, "1 big bowl")
        self.assertEqual(recipe.get_steps(), ["Cook the tomatoes.", "Add the basil."])
        self.assertEqual(recipe.get_summary(), "Tomatoes, Basil")

        self.user.profile.dietitian = self.dietitian
        self.user.profile.save()
        page = self.client.get(reverse("plan_builder", args=[self.user.id]))
        self.assertContains(page, recipe.photo.url)

        self.client.force_login(self.user)
        for name in ["recipes_guides", "meal_plans"]:
            page = self.client.get(reverse(name))
            self.assertContains(page, "Tomato soup")
            self.assertContains(page, "None known")

    def test_bad_recipes_are_not_saved(self):
        count = Recipe.objects.count()
        bad_changes = [
            {"title": ""}, {"category": "party"}, {"calories": -5}, {"calories": "many"},
            {"serving": '""'}, {"photo": ""},
            {"file_name": "page.html"}, {"file_data": b"<script>alert(1)</script>"},
        ]
        for changes in bad_changes:
            self.assertContains(self.send_recipe(**changes), "Recipe Not Saved")
        self.assertEqual(Recipe.objects.count(), count)

    def test_users_cannot_add_recipes(self):
        self.client.force_login(self.user)
        self.assertEqual(self.send_recipe().status_code, 302)
        self.assertFalse(Recipe.objects.filter(title="Tomato soup").exists())

    def test_recipe_text_is_escaped(self):
        self.send_recipe(title="<b>Bold</b>")
        self.client.force_login(self.user)
        self.assertNotContains(self.client.get(reverse("recipes_guides")), "<b>Bold</b>")

    def test_filters(self):
        self.client.force_login(self.user)
        url = reverse("meal_plans") + "?recipes="
        for recipe in self.client.get(url + "breakfast").context["recipes"]:
            self.assertEqual(recipe.category, "breakfast")
        for recipe in self.client.get(url + "vegetarian").context["recipes"]:
            self.assertTrue(recipe.is_vegetarian)
        quick = self.client.get(url + "quick").context["recipes"]
        self.assertTrue(quick)
        for recipe in quick:
            self.assertLessEqual(recipe.get_total_minutes(), 15)


# Tests for the admin page.
class AdminTests(AccountTestCase):

    # One admin, one user and one approved dietitian.
    def setUp(self):
        self.admin = self.make_user("admin@test.com", "admin")
        self.user = self.make_finished_user("user@test.com")
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.rice = Food.objects.get(name="Steamed white rice")
        self.client.force_login(self.admin)

    # Send the "Add User" form.
    def send_user(self, **changes):
        data = {"full_name": "New Person", "email": "New@Test.com", "goal": "", "dietitian": ""}
        return self.client.post(reverse("add_user"), {**data, **changes})

    # Send the "Add Food Item" form.
    def send_food(self, **changes):
        data = {
            "name": "Mango", "category": "produce", "serving": "1 cup",
            "calories": 99, "protein": "1.4", "carbs": "24.7", "fat": "0.6",
        }
        return self.client.post(reverse("add_food"), {**data, **changes})

    # Log one serving of rice (130 kcal), some days ago.
    def log_rice(self, days_ago=0):
        eaten_at = timezone.now() - timedelta(days=days_ago)
        meal = Meal.objects.create(user=self.user, meal_type="lunch", eaten_at=eaten_at)
        MealItem.objects.create(meal=meal, food=self.rice, servings=1)

    def test_add_user_with_temporary_password(self):
        self.send_user(goal="maintain", dietitian=self.dietitian.id, role="admin")
        user = User.objects.get(email="new@test.com")
        self.assertEqual([user.role, user.is_staff], ["user", False])
        self.assertEqual(user.profile.primary_goal, "maintain")
        self.assertEqual(user.profile.dietitian, self.dietitian)
        # The password is shown one time, and it works.
        page = self.client.get(reverse("admin_dashboard"))
        text = [str(message) for message in page.context["messages"]][0]
        password = text.split("Temporary password: ")[1].split()[0]
        self.assertNotContains(self.client.get(reverse("admin_dashboard")), password)
        self.client.logout()
        self.assertRedirects(self.send_login("new@test.com", password), reverse("profile_step_1"))

    def test_bad_users_are_not_added(self):
        for changes in [
            {"full_name": ""}, {"email": "wrong"}, {"email": "USER@test.com"},
            {"goal": "fly"}, {"dietitian": self.user.id},
        ]:
            page = self.send_user(**changes)
            self.assertTrue(page.context["user_form"].errors)
            self.assertContains(page, 'role="alert"')
        self.assertEqual(User.objects.count(), 3)

    def test_remove_and_restore_user(self):
        self.user.profile.dietitian = self.dietitian
        self.user.profile.save()
        self.log_rice()
        url = reverse("change_user_status", args=[self.user.id])
        self.client.post(url, {"action": "remove"})
        self.assertContains(self.client.get(reverse("admin_dashboard")), "Restore")
        self.assertEqual(Meal.objects.count(), 1)

        # The user cannot log in, and the dietitian does not see the client.
        self.client.logout()
        self.assertEqual(self.send_login("user@test.com").status_code, 200)
        self.client.force_login(self.dietitian)
        self.assertNotContains(self.client.get(reverse("clients")), "user@test.com")
        page = self.client.get(reverse("client_details", args=[self.user.id]))
        self.assertEqual(page.status_code, 404)

        self.client.force_login(self.admin)
        self.client.post(url, {"action": "restore"})
        self.client.logout()
        self.assertRedirects(self.send_login("user@test.com"), reverse("overview"))

    def test_removed_user_is_logged_out(self):
        self.client.force_login(self.user)
        User.objects.filter(id=self.user.id).update(is_active=False)
        self.assertIn(reverse("login"), self.client.get(reverse("overview")).url)

    def test_admin_cannot_remove_an_admin_or_dietitian_here(self):
        for account in [self.admin, self.dietitian]:
            url = reverse("change_user_status", args=[account.id])
            self.assertEqual(self.client.post(url, {"action": "remove"}).status_code, 404)

    def test_add_and_delete_food(self):
        self.send_food(category="Produce")
        food = Food.objects.get(name="Mango")
        self.assertEqual([food.category, food.calories], ["produce", 99])
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("meals")), "Mango")
        self.client.force_login(self.admin)
        self.client.post(reverse("delete_food", args=[food.id]))
        self.assertFalse(Food.objects.filter(name="Mango").exists())

    def test_used_food_is_not_deleted(self):
        self.log_rice()
        self.client.post(reverse("delete_food", args=[self.rice.id]))
        self.assertTrue(Food.objects.filter(id=self.rice.id).exists())
        self.assertContains(self.client.get(reverse("admin_dashboard")), "cannot be deleted")

    def test_bad_foods_are_not_added(self):
        count = Food.objects.count()
        for changes in [
            {"name": ""}, {"name": "BANANA"}, {"category": "sweets"}, {"calories": -1},
            {"calories": "many"}, {"protein": -1}, {"fat": 5000}, {"carbs": "NaN"},
        ]:
            page = self.send_food(**changes)
            self.assertTrue(page.context["food_form"].errors, changes)
        self.assertEqual(Food.objects.count(), count)

    def test_search(self):
        self.make_dietitian("wait@test.com", "pending")
        page = self.client.get(reverse("admin_dashboard") + "?q=wait")
        self.assertEqual([len(page.context["waiting"]), len(page.context["users"])], [1, 0])
        self.assertEqual(page.context["user_count"], 1)
        page = self.client.get(reverse("admin_dashboard") + "?q=RICE")
        self.assertEqual(list(page.context["foods"]), [self.rice])

    def test_report(self):
        for days_ago in range(3):
            self.log_rice(days_ago)
        self.assertEqual(get_report("week", "regular"), [])
        self.log_rice(3)
        self.log_rice(3)
        # 5 x 130 kcal on 4 days.
        self.assertEqual(get_report("week", "regular")[0]["average"], 162)
        self.assertEqual(get_report("month", "irregular")[0]["average"], 162)
        page = self.client.get(reverse("admin_dashboard") + "?period=month&type=irregular")
        self.assertContains(page, "162 kcal/day")
        self.assertEqual(self.client.get(reverse("admin_dashboard") + "?period=x").status_code, 200)

    def test_only_admins_can_use_the_admin_page(self):
        posts = [
            reverse("add_user"), reverse("add_food"),
            reverse("change_user_status", args=[self.user.id]),
            reverse("delete_food", args=[self.rice.id]),
        ]
        users, foods = User.objects.count(), Food.objects.count()
        for account in [self.user, self.dietitian, None]:
            self.client.logout()
            if account:
                self.client.force_login(account)
            self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 302)
            for url in posts:
                self.assertEqual(self.client.post(url, {"action": "remove"}).status_code, 302)
            self.send_user()
            self.send_food()
        self.assertEqual([User.objects.count(), Food.objects.count()], [users, foods])
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)


# Tests for the messages between a dietitian and a client.
class MessageTests(AccountTestCase):

    # A dietitian with two clients, and another dietitian with one client.
    def setUp(self):
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.other_dietitian = self.make_dietitian("d2@test.com", "approved").user
        self.ana = self.make_client("ana@test.com", self.dietitian)
        self.bob = self.make_client("bob@test.com", self.dietitian)
        self.eve = self.make_client("eve@test.com", self.other_dietitian)

    # Create a finished user who is assigned to a dietitian.
    def make_client(self, email, dietitian):
        user = self.make_finished_user(email)
        user.profile.dietitian = dietitian
        user.profile.save()
        return user

    # Log in as one person and send a message to another person.
    def send(self, sender, receiver, text="Hello", **extra):
        self.client.force_login(sender)
        return self.client.post(
            reverse("send_message", args=[receiver.id]), {"text": text, **extra}
        )

    # Log in as one person and ask for the messages after an ID.
    def check(self, person, other, after=0):
        self.client.force_login(person)
        return self.client.get(reverse("new_messages", args=[other.id]), {"after": after})

    def test_client_and_dietitian_can_write_to_each_other(self):
        self.assertRedirects(
            self.send(self.ana, self.dietitian, "Can I eat rice?"),
            reverse("client_messages") + "#message-form", fetch_redirect_response=False,
        )
        self.client.force_login(self.dietitian)
        page = reverse("dietitian_conversation", args=[self.ana.id])
        self.assertContains(self.client.get(page), "Can I eat rice?")
        self.assertRedirects(
            self.send(self.dietitian, self.ana, "Yes, one cup."),
            page + "#message-form", fetch_redirect_response=False,
        )
        self.client.force_login(self.ana)
        self.assertContains(self.client.get(reverse("client_messages")), "Yes, one cup.")

    def test_nobody_can_use_the_conversation_of_other_people(self):
        self.send(self.ana, self.dietitian, "Private text")
        pairs = [
            (self.ana, self.other_dietitian), (self.ana, self.bob), (self.ana, self.ana),
            (self.eve, self.dietitian), (self.other_dietitian, self.ana),
            (self.dietitian, self.eve), (self.make_user("boss@test.com", "admin"), self.ana),
        ]
        for person, other in pairs:
            self.assertEqual(self.send(person, other).status_code, 404)
            self.assertEqual(self.check(person, other).status_code, 404)
        self.assertEqual(Message.objects.count(), 1)
        self.client.force_login(self.other_dietitian)
        response = self.client.get(reverse("dietitian_conversation", args=[self.ana.id]))
        self.assertEqual(response.status_code, 404)

    def test_pages_need_the_right_role(self):
        for page in ["client_messages", "dietitian_messages"]:
            self.client.logout()
            self.assertIn(reverse("login"), self.client.get(reverse(page)).url)
        self.client.force_login(self.ana)
        self.assertRedirects(self.client.get(reverse("dietitian_messages")), reverse("overview"))
        self.client.force_login(self.dietitian)
        self.assertRedirects(
            self.client.get(reverse("client_messages")), reverse("dietitian_dashboard")
        )
        waiting = self.make_dietitian("wait@test.com", "pending").user
        self.assertEqual(self.send(waiting, self.ana).status_code, 404)

    def test_new_messages_only_returns_newer_messages(self):
        self.send(self.ana, self.dietitian, "First")
        self.send(self.ana, self.dietitian, "Second")
        first, second = Message.objects.order_by("id")
        data = self.check(self.dietitian, self.ana, first.id).json()
        self.assertIn("Second", data["messages_html"])
        self.assertNotIn("First", data["messages_html"])
        # The date is already on the page, so it is not shown again.
        self.assertNotIn("chat-date", data["messages_html"])
        self.assertEqual(data["last_id"], second.id)
        data = self.check(self.dietitian, self.ana, second.id).json()
        self.assertEqual(data["last_id"], 0)
        self.assertNotIn("<div", data["messages_html"])
        # Wrong text in the address does not crash.
        for wrong in ["abc", "", "-1", "9" * 40]:
            self.assertEqual(self.check(self.dietitian, self.ana, wrong).status_code, 200)

    def test_unread_messages_are_counted_until_they_are_opened(self):
        self.send(self.ana, self.dietitian)
        self.send(self.bob, self.dietitian)
        self.send(self.bob, self.dietitian)
        self.client.force_login(self.dietitian)
        self.assertEqual(self.client.get(reverse("dietitian_dashboard")).context["unread_count"], 3)
        # Looking at Ana's conversation leaves the 2 messages of Bob unread.
        data = self.check(self.dietitian, self.ana).json()
        self.assertEqual(data["unread_total"], 2)
        self.assertIn('<span class="unread-count">2</span>', data["conversations_html"])
        self.client.get(reverse("dietitian_conversation", args=[self.bob.id]))
        self.assertEqual(self.client.get(reverse("clients")).context["unread_count"], 0)

    def test_reading_does_not_mark_own_messages(self):
        self.send(self.ana, self.dietitian)
        self.client.get(reverse("client_messages"))
        self.assertFalse(Message.objects.get().is_read)

    def test_html_in_a_message_is_shown_as_text(self):
        self.send(self.ana, self.dietitian, "<script>alert(1)</script>")
        data = self.check(self.dietitian, self.ana).json()
        for html in [data["messages_html"], data["conversations_html"]]:
            self.assertNotIn("<script>", html)
            self.assertIn("&lt;script&gt;", html)

    def test_empty_and_too_long_messages_are_not_saved(self):
        for text in ["", "   ", "a" * 2001]:
            self.send(self.ana, self.dietitian, text)
        self.assertEqual(Message.objects.count(), 0)
        self.assertContains(self.client.get(reverse("client_messages")), "This field is required.")
        # A new line counts as one character, like in the browser.
        self.send(self.ana, self.dietitian, "a" * 1998 + "\r\n" + "b")
        self.assertEqual(Message.objects.count(), 1)

    def test_only_a_dietitian_can_send_a_recommendation(self):
        self.send(self.dietitian, self.ana, "Drink water", category="hydration")
        self.send(self.ana, self.dietitian, "Thanks", category="diet")
        self.assertEqual(Message.objects.get(text="Thanks").category, "")
        response = self.client.get(reverse("client_messages"))
        self.assertContains(response, "Hydration recommendation")

    def test_long_conversation_shows_the_newest_messages_first(self):
        for number in range(31):
            Message.objects.create(sender=self.dietitian, receiver=self.ana, text=f"Note-{number}.")
        self.client.force_login(self.ana)
        response = self.client.get(reverse("client_messages"))
        self.assertNotContains(response, "Note-0.")
        self.assertContains(response, "Load earlier messages")
        response = self.client.get(reverse("client_messages"), {"all": "yes"})
        self.assertContains(response, "Note-0.")
        self.assertNotContains(response, "Load earlier messages")

    def test_empty_pages(self):
        self.client.force_login(self.make_finished_user("new@test.com"))
        self.assertContains(self.client.get(reverse("client_messages")), "No dietitian yet")
        self.client.force_login(self.make_dietitian("d3@test.com", "approved").user)
        response = self.client.get(reverse("dietitian_messages"))
        self.assertContains(response, "You have no clients yet")

    # After a new assignment, the new dietitian cannot read the old messages.
    def test_new_dietitian_does_not_see_old_messages(self):
        self.send(self.ana, self.dietitian, "Old secret")
        self.ana.profile.dietitian = self.other_dietitian
        self.ana.profile.save()
        self.client.force_login(self.other_dietitian)
        response = self.client.get(reverse("dietitian_conversation", args=[self.ana.id]))
        self.assertNotContains(response, "Old secret")
        self.assertEqual(self.check(self.dietitian, self.ana).status_code, 404)
        self.client.force_login(self.dietitian)
        self.assertEqual(self.client.get(reverse("dietitian_dashboard")).context["unread_count"], 0)


# Tests for the "My dietitian" page.
class MyDietitianTests(AccountTestCase):

    # A user, and two approved dietitians.
    def setUp(self):
        self.user = self.make_finished_user("u@test.com")
        self.first = self.make_named_dietitian("Sarah Ahmed", "Clinical nutrition", 8)
        self.second = self.make_named_dietitian("Marcus Vance", "Sports nutrition", 10)
        self.client.force_login(self.user)

    # Create an approved dietitian with a name, specialty and experience.
    def make_named_dietitian(self, name, specialty, years, status="approved"):
        first_name, last_name = name.split()
        profile = self.make_dietitian(f"{first_name}@test.com".lower(), status)
        profile.specialty = specialty
        profile.experience_years = years
        profile.save()
        profile.user.first_name = first_name
        profile.user.last_name = last_name
        profile.user.save()
        return profile

    # Assign a dietitian to the user.
    def assign(self, dietitian_profile):
        self.user.profile.dietitian = dietitian_profile.user
        self.user.profile.save()

    def test_user_without_dietitian_sees_a_message(self):
        response = self.client.get(reverse("my_dietitian"))
        self.assertContains(response, "No dietitian yet")
        self.assertNotContains(response, "Message dietitian")

    def test_page_shows_the_assigned_dietitian(self):
        self.assign(self.first)
        response = self.client.get(reverse("my_dietitian"))
        self.assertEqual(response.context["assigned"], self.first)
        self.assertContains(response, "<h3>Sarah Ahmed</h3>", html=True)
        self.assertContains(response, "8 years&#x27; experience")
        self.assertNotContains(response, "No dietitian yet")
        # The assigned dietitian is not repeated in the directory.
        self.assertEqual(list(response.context["dietitians"]), [self.second])

    def test_directory_only_shows_approved_dietitians_without_emails(self):
        self.make_named_dietitian("Wanda Waiting", "Clinical nutrition", 1, "pending")
        response = self.client.get(reverse("my_dietitian"))
        self.assertNotContains(response, "Wanda")
        self.assertNotContains(response, "marcus@test.com")

    def test_directory_search_filter_and_sort(self):
        for query, expected in [
            ({"q": "marcus"}, [self.second]),
            ({"q": "clinical"}, [self.first]),
            ({"specialty": "Sports nutrition"}, [self.second]),
            ({"sort": "experience"}, [self.second, self.first]),
            ({"q": "nobody"}, []),
        ]:
            response = self.client.get(reverse("my_dietitian"), query)
            self.assertEqual(list(response.context["dietitians"]), expected)

    def test_view_profile_link_on_the_messages_page(self):
        self.assign(self.first)
        link = reverse("my_dietitian") + "#assigned-profile"
        self.assertContains(
            self.client.get(reverse("client_messages")), f'<a href="{link}">View profile</a>', html=True
        )

    def test_other_roles_cannot_open_the_page(self):
        self.client.force_login(self.first.user)
        self.assertRedirects(
            self.client.get(reverse("my_dietitian")), reverse("dietitian_dashboard")
        )
        self.client.logout()
        self.assertIn(reverse("login"), self.client.get(reverse("my_dietitian")).url)


# Tests for the user's own profile page.
class UserProfileTests(AccountTestCase):

    def setUp(self):
        self.user = self.make_finished_user("u@test.com")
        self.client.force_login(self.user)

    # Send the "Personal details" form.
    def send_personal(self, **changes):
        data = {"full_name": "Alex Morgan", "email": "Alex@Test.com", "date_of_birth": "1994-06-18"}
        data.update(changes)
        return self.client.post(reverse("save_personal_details"), data, follow=True)

    # Send the "Health profile" form.
    def send_health(self, **changes):
        data = {
            "height_cm": "170", "weight_kg": "55", "activity_level": "high",
            "primary_goal": "lose-weight", "dietary_notes": "No nuts",
        }
        data.update(changes)
        return self.client.post(reverse("save_health_profile"), data, follow=True)

    def test_personal_details_are_saved(self):
        response = self.send_personal()
        self.assertContains(response, "Your personal details are saved.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.get_full_name(), "Alex Morgan")
        self.assertEqual(self.user.profile.date_of_birth, date(1994, 6, 18))
        # The new email works for the next login.
        self.client.logout()
        self.assertRedirects(self.send_login("alex@test.com"), reverse("overview"))

    def test_email_of_another_account_is_refused(self):
        self.make_user("taken@test.com", "user")
        response = self.send_personal(email="TAKEN@test.com")
        self.assertContains(response, "An account with this email already exists.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "u@test.com")
        # Keeping the own email is fine.
        self.assertContains(self.send_personal(email="u@test.com"), "are saved.")

    def test_wrong_personal_details_are_refused(self):
        tomorrow = timezone.localdate() + timedelta(days=2)
        for changes in [{"full_name": ""}, {"email": "abc"}, {"date_of_birth": tomorrow}]:
            self.assertContains(self.send_personal(**changes), "Not saved")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "u@test.com")

    def test_role_cannot_be_changed_with_the_profile_form(self):
        self.send_personal(role="admin", is_superuser="on")
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, "user")
        self.assertFalse(self.user.is_superuser)

    def test_health_profile_is_saved(self):
        self.assertContains(self.send_health(), "Your health profile is saved.")
        profile = Profile.objects.get(user=self.user)
        self.assertEqual((profile.height_cm, profile.activity_level), (170, "high"))
        self.assertEqual((profile.primary_goal, profile.dietary_notes), ("lose-weight", "No nuts"))
        # The weight is the same as before, so there is no new weight entry.
        self.assertEqual(WeightEntry.objects.count(), 0)

    def test_new_weight_is_added_to_the_weight_history(self):
        self.send_health(weight_kg="60.5")
        entry = WeightEntry.objects.get(user=self.user)
        self.assertEqual((entry.date, float(entry.weight_kg)), (timezone.localdate(), 60.5))

    def test_wrong_health_values_are_refused(self):
        for changes in [{"height_cm": ""}, {"weight_kg": "0"}, {"activity_level": "x"}]:
            self.assertContains(self.send_health(**changes), "Not saved")
        self.assertEqual(Profile.objects.get(user=self.user).height_cm, 160)

    def test_preferences_are_saved(self):
        self.client.post(reverse("save_preferences"), {"units": "metric", "remind_meals": "on"})
        profile = Profile.objects.get(user=self.user)
        self.assertEqual(
            (profile.remind_water, profile.remind_meals, profile.remind_appointments),
            (False, True, False),
        )
        response = self.client.post(reverse("save_preferences"), {"units": "imperial"})
        self.assertContains(response, "Only metric units")

    def test_dietitian_sees_the_dietary_notes(self):
        dietitian = self.make_dietitian("d@test.com", "approved").user
        self.user.profile.dietitian = dietitian
        self.user.profile.save()
        self.send_health()
        self.client.force_login(dietitian)
        response = self.client.get(reverse("client_details", args=[self.user.id]))
        self.assertContains(response, "No nuts")

    def test_other_roles_have_no_profile_page(self):
        admin = self.make_user("a@test.com", "admin")
        self.client.force_login(admin)
        self.assertRedirects(self.client.get(reverse("user_profile")), reverse("admin_dashboard"))
        for page in ["save_personal_details", "save_health_profile", "save_preferences"]:
            self.assertRedirects(self.client.post(reverse(page)), reverse("admin_dashboard"))


# Tests for changing the password.
class ChangePasswordTests(AccountTestCase):

    # Send the change password form.
    def send(self, old=PASSWORD, new="Blue-Carrot-77", confirm="Blue-Carrot-77"):
        return self.client.post(reverse("change_password"), {
            "old_password": old, "new_password1": new, "new_password2": confirm,
        }, follow=True)

    def test_every_role_can_change_the_password(self):
        people = [
            (self.make_finished_user("u@test.com"), "overview"),
            (self.make_dietitian("d@test.com", "approved").user, "dietitian_dashboard"),
            (self.make_user("a@test.com", "admin"), "admin_dashboard"),
        ]
        for person, start_page in people:
            self.client.force_login(person)
            self.assertContains(self.send(), "Your password is changed.")
            # The person is still logged in.
            self.assertEqual(self.client.get(reverse(start_page)).status_code, 200)
            self.client.logout()
            # The old password stops working and the new one works.
            self.assertContains(self.send_login(person.email), "not correct")
            response = self.send_login(person.email, "Blue-Carrot-77")
            self.assertRedirects(response, reverse(start_page))
            self.client.logout()

    def test_wrong_passwords_are_refused(self):
        user = self.make_finished_user("u@test.com")
        admin = self.make_user("a@test.com", "admin")
        for person in [user, admin]:
            self.client.force_login(person)
            self.assertContains(self.send(old="wrong"), "Your old password was entered incorrectly")
            self.assertContains(self.send(confirm="other"), "didn’t match")
            self.assertContains(self.send(new="123", confirm="123"), "too short")
            person.refresh_from_db()
            self.assertTrue(person.check_password(PASSWORD))

    def test_users_change_it_on_the_profile_page(self):
        self.client.force_login(self.make_finished_user("u@test.com"))
        self.assertRedirects(
            self.client.get(reverse("change_password")),
            reverse("user_profile") + "#change-password",
        )

    def test_visitors_must_log_in(self):
        self.assertIn(reverse("login"), self.client.get(reverse("change_password")).url)

    def test_dashboards_link_to_the_password_page(self):
        for person, page in [
            (self.make_dietitian("d@test.com", "approved").user, "dietitian_dashboard"),
            (self.make_user("a@test.com", "admin"), "admin_dashboard"),
        ]:
            self.client.force_login(person)
            self.assertContains(self.client.get(reverse(page)), f'href="{reverse("change_password")}"')


# Tests for the "Forgot password" pages. During tests, Django keeps emails in mail.outbox.
class ForgotPasswordTests(AccountTestCase):

    # Ask for a reset link.
    def ask(self, email):
        return self.client.post(reverse("password_reset"), {"email": email}, follow=True)

    # Return the link that is written in the newest email.
    def get_link(self):
        for line in mail.outbox[-1].body.splitlines():
            if line.startswith("http://testserver"):
                return line.replace("http://testserver", "")

    # Open the link and send the new password.
    def choose_password(self, link, new="Blue-Carrot-77", confirm="Blue-Carrot-77"):
        page = self.client.get(link, follow=True)
        address = page.redirect_chain[-1][0] if page.redirect_chain else link
        return self.client.post(
            address, {"new_password1": new, "new_password2": confirm}, follow=True
        )

    def test_login_page_links_to_forgot_password(self):
        self.assertContains(self.client.get(reverse("login")), f'href="{reverse("password_reset")}"')

    def test_every_role_can_reset_the_password(self):
        people = [
            (self.make_finished_user("u@test.com"), "overview"),
            (self.make_dietitian("d@test.com", "approved").user, "dietitian_dashboard"),
            (self.make_user("a@test.com", "admin"), "admin_dashboard"),
        ]
        for person, start_page in people:
            self.ask(person.email.upper())
            self.assertEqual(mail.outbox[-1].to, [person.email])
            response = self.choose_password(self.get_link())
            self.assertContains(response, "Your password is changed.")
            self.assertContains(self.send_login(person.email), "not correct")
            response = self.send_login(person.email, "Blue-Carrot-77")
            self.assertRedirects(response, reverse(start_page))
            self.client.logout()

    def test_same_message_with_and_without_an_account(self):
        self.make_finished_user("u@test.com")
        removed = self.make_finished_user("removed@test.com")
        removed.is_active = False
        removed.save()
        real = self.ask("u@test.com")
        self.assertEqual(len(mail.outbox), 1)
        for email in ["nobody@test.com", "removed@test.com"]:
            other = self.ask(email)
            self.assertEqual(other.redirect_chain, real.redirect_chain)
            self.assertEqual(other.content, real.content)
        # Only the real, active account got an email.
        self.assertEqual(len(mail.outbox), 1)

    def test_link_works_only_once(self):
        self.make_finished_user("u@test.com")
        self.ask("u@test.com")
        link = self.get_link()
        self.choose_password(link)
        self.assertContains(self.client.get(link, follow=True), "This link does not work.")

    def test_wrong_link_does_not_work(self):
        user = self.make_finished_user("u@test.com")
        link = reverse("password_reset_confirm", args=["MQ", "wrong-token"])
        self.assertContains(self.client.get(link), "This link does not work.")
        self.choose_password(link)
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))

    @override_settings(PASSWORD_RESET_TIMEOUT=-1)
    def test_old_link_does_not_work(self):
        self.make_finished_user("u@test.com")
        self.ask("u@test.com")
        self.assertContains(self.client.get(self.get_link()), "This link does not work.")

    def test_bad_new_passwords_are_refused(self):
        user = self.make_finished_user("u@test.com")
        self.ask("u@test.com")
        link = self.get_link()
        self.assertContains(self.choose_password(link, confirm="other"), "didn’t match")
        self.assertContains(self.choose_password(link, "123", "123"), "too short")
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))


# Tests for the "Favorites" tab of the meal logger.
class FavoriteFoodTests(AccountTestCase):

    def setUp(self):
        self.user = self.make_finished_user("u@test.com")
        self.food = Food.objects.first()
        self.address = reverse("change_favorite", args=[self.food.id])
        self.client.force_login(self.user)

    def test_save_and_unsave_a_food(self):
        self.assertEqual(self.client.post(self.address).json(), {"saved": True})
        response = self.client.get(reverse("meals"))
        self.assertEqual(response.context["favorite_food_ids"], {self.food.id})
        self.assertContains(response, '<span id="favorite-count">1</span>', html=True)
        self.assertContains(response, ">Saved</a>", count=1)
        self.assertEqual(self.client.post(self.address).json(), {"saved": False})
        self.assertEqual(FavoriteFood.objects.count(), 0)

    def test_same_food_cannot_be_saved_twice(self):
        FavoriteFood.objects.create(user=self.user, food=self.food)
        with self.assertRaises(IntegrityError), transaction.atomic():
            FavoriteFood.objects.create(user=self.user, food=self.food)

    def test_every_user_has_own_favorites(self):
        self.client.post(self.address)
        self.client.force_login(self.make_finished_user("other@test.com"))
        response = self.client.get(reverse("meals"))
        self.assertEqual(response.context["favorite_food_ids"], set())
        # Saving the same food does not remove it for the first user.
        self.assertEqual(self.client.post(self.address).json(), {"saved": True})
        self.assertEqual(FavoriteFood.objects.count(), 2)

    def test_wrong_requests_change_nothing(self):
        self.assertEqual(self.client.get(self.address).status_code, 405)
        response = self.client.post(reverse("change_favorite", args=[9999]))
        self.assertEqual(response.status_code, 404)
        self.client.force_login(self.make_user("a@test.com", "admin"))
        self.assertRedirects(self.client.post(self.address), reverse("admin_dashboard"))
        self.client.logout()
        self.assertIn(reverse("login"), self.client.post(self.address).url)
        self.assertEqual(FavoriteFood.objects.count(), 0)


# Tests for the search boxes and the search page.
class SearchTests(AccountTestCase):

    # Two users with the same dietitian. Both have the same kind of data.
    def setUp(self):
        self.dietitian = self.make_dietitian("d@test.com", "approved").user
        self.dietitian.first_name = "Dana"
        self.dietitian.save()
        self.user = self.make_client("u@test.com")
        self.other_user = self.make_client("other@test.com")
        self.client.force_login(self.user)

    # Create a finished user of the dietitian.
    def make_client(self, email):
        user = self.make_finished_user(email)
        user.profile.dietitian = self.dietitian
        user.profile.save()
        return user

    # Search and return the results, for example {"Foods": ["Banana"]}.
    def search(self, text):
        response = self.client.get(reverse("search"), {"q": text})
        return {
            heading: [row["title"] for row in rows]
            for heading, rows in response.context["groups"]
        }

    # Log a meal with one food.
    def log_meal(self, user, food_name, eaten_at=None):
        meal = Meal.objects.create(user=user, meal_type="lunch", eaten_at=eaten_at or timezone.now())
        MealItem.objects.create(meal=meal, food=Food.objects.get(name=food_name))
        return meal

    def test_own_meals_are_found_and_the_link_works(self):
        old = self.log_meal(self.user, "Banana", timezone.now() - timedelta(days=90))
        self.log_meal(self.other_user, "Banana")
        self.assertEqual(self.search("BANAN")["Meals"], ["Banana"])
        self.assertEqual(self.search("lunch")["Meals"], ["Banana"])
        response = self.client.get(reverse("search"), {"q": "banana"})
        link = dict(response.context["groups"])["Meals"][0]["link"]
        self.assertEqual(link, reverse("edit_meal", args=[old.id]) + "#meal-logger")
        self.assertEqual(self.client.get(link).status_code, 200)

    def test_foods_and_recipes_are_found_by_everyone(self):
        results = self.search("banana")
        self.assertIn("Banana", results["Foods"])
        self.assertIn("Banana with Greek yogurt", results["Recipes"])
        self.assertNotIn("Meals", results)

    def test_only_own_published_plans_are_found(self):
        today = timezone.localdate()
        for user, status, days in [
            (self.user, "published", 0), (self.user, "draft", 10), (self.other_user, "published", 0),
        ]:
            MealPlan.objects.create(
                client=user, dietitian=self.dietitian, status=status,
                start_date=today + timedelta(days=days), notes="Eat slowly",
            )
        own = MealPlan.objects.get(client=self.user, status="published")
        recipe = Recipe.objects.first()
        for day in [1, 2]:
            MealPlanItem.objects.create(plan=own, day_number=day, meal_type="lunch", recipe=recipe)
        for text in ["slowly", "dana", recipe.title]:
            self.assertEqual(len(self.search(text)["Meal plans"]), 1)

    def test_habits_are_found_by_word_or_date(self):
        day = date(2026, 3, 5)
        for user, amount in [(self.user, 250), (self.other_user, 999)]:
            drunk_at = timezone.make_aware(datetime(2026, 3, 5, 9, 0))
            WaterEntry.objects.create(user=user, amount_ml=amount, drunk_at=drunk_at)
            SleepEntry.objects.create(user=user, date=day, bedtime="23:00", wake_time="06:30")
            WeightEntry.objects.create(user=user, date=day, weight_kg=60)
        self.assertEqual(self.search("Water")["Habits"], ["Water: 250 ml"])
        self.assertEqual(self.search("sleep")["Habits"], ["Sleep: 7h 30m"])
        self.assertEqual(self.search("weight")["Habits"], ["Weight: 60.0 kg"])
        self.assertEqual(len(self.search("2026-03-05")["Habits"]), 3)
        for text in ["2026-03-06", "2026-13-45", "250"]:
            self.assertNotIn("Habits", self.search(text))

    def test_only_the_chat_with_the_current_dietitian_is_searched(self):
        old_dietitian = self.make_dietitian("old@test.com", "approved").user
        Message.objects.create(sender=self.dietitian, receiver=self.user, text="Try lentils A")
        Message.objects.create(sender=self.user, receiver=self.dietitian, text="Lentils are nice B")
        Message.objects.create(sender=old_dietitian, receiver=self.user, text="Old lentils C")
        Message.objects.create(sender=self.dietitian, receiver=self.other_user, text="Secret lentils D")
        self.assertEqual(self.search("lentils")["Messages"], ["Lentils are nice B", "Try lentils A"])
        self.user.profile.dietitian = None
        self.user.profile.save()
        self.assertNotIn("Messages", self.search("lentils"))

    def test_articles_and_settings_are_found(self):
        self.assertEqual(self.search("password"), {"Pages": ["Security"]})
        self.assertIn("Make meal prep work for your week", self.search("meal prep")["Pages"])

    # Every title in the fixed list must really be on its page.
    def test_fixed_list_matches_the_pages(self):
        for title, detail, page, section in PAGES:
            response = self.client.get(reverse(page))
            self.assertContains(response, escape(title))
            self.assertContains(response, f'id="{section[1:]}"')

    def test_at_most_ten_results(self):
        for number in range(12):
            self.log_meal(self.user, "Banana")
            WaterEntry.objects.create(user=self.user, amount_ml=100, drunk_at=timezone.now())
        self.assertEqual(len(self.search("banana")["Meals"]), 10)
        self.assertEqual(len(self.search("water")["Habits"]), 10)

    def test_empty_search_and_no_results(self):
        for text in ["", "   "]:
            response = self.client.get(reverse("search"), {"q": text})
            self.assertContains(response, "Type a word in the search box")
        response = self.client.get(reverse("search"), {"q": "<b>zzz</b>"})
        self.assertContains(response, "No results found")
        # Special signs are shown as text and have no meaning in the search.
        self.assertNotContains(response, "<b>zzz")
        self.assertEqual(self.search("%"), {})

    def test_every_page_opens_the_right_search(self):
        for page in ["overview", "meals", "habits", "meal_plans", "client_messages",
                     "recipes_guides", "user_profile", "search"]:
            response = self.client.get(reverse(page))
            self.assertContains(response, f'<form id="search-form" action="{reverse("search")}"')
        response = self.client.get(reverse("my_dietitian"))
        self.assertContains(response, f'action="{reverse("my_dietitian")}#dietitian-directory" method="get" hidden')

    def test_other_roles_and_visitors_cannot_search(self):
        self.client.force_login(self.dietitian)
        self.assertRedirects(self.client.get(reverse("search")), reverse("dietitian_dashboard"))
        self.client.logout()
        self.assertIn(reverse("login"), self.client.get(reverse("search")).url)


# Tests for the notifications of the users.
class NotificationTests(AccountTestCase):

    # A user with a dietitian, and another user.
    def setUp(self):
        self.dietitian = self.make_dietitian("d@test.com", "approved").user
        self.dietitian.first_name = "Dana"
        self.dietitian.save()
        self.user = self.make_finished_user("u@test.com")
        self.user.profile.dietitian = self.dietitian
        self.user.profile.save()
        self.other_user = self.make_finished_user("other@test.com")
        self.food = Food.objects.create(
            name="Test cake", category="grains", serving="1 slice", calories=1000,
            protein=1, carbs=1, fat=1,
        )

    # Return the texts of the user's notifications, oldest first.
    def get_texts(self, user):
        return list(Notification.objects.filter(user=user).order_by("id").values_list("text", flat=True))

    # Log a meal with some servings of 1,000 kcal.
    def log_meal(self, servings):
        self.client.force_login(self.user)
        self.client.post(reverse("meals"), {"meal_type": "lunch", f"food_{self.food.id}": servings})

    # Set today's calorie limit as the dietitian.
    def set_limit(self, calories, day=None):
        self.client.force_login(self.dietitian)
        self.client.post(
            reverse("save_calorie_limit", args=[self.user.id]),
            {"limit-date": day or timezone.localdate(), "limit-calories": calories},
        )

    # Save a full 7-day plan as the dietitian. The action is "draft" or "publish".
    def send_plan(self, action):
        recipe = Recipe.objects.filter(category="lunch").first()
        data = {"start_date": timezone.localdate(), "action": action}
        for day in range(1, 8):
            data[f"d{day}-lunch"] = recipe.id
        plan = MealPlan.objects.first()
        data["plan_id"] = plan.id if plan else ""
        self.client.force_login(self.dietitian)
        self.client.post(reverse("plan_builder", args=[self.user.id]), data)

    def test_message_makes_a_notification_for_the_user(self):
        self.client.force_login(self.dietitian)
        self.client.post(reverse("send_message", args=[self.user.id]), {"text": "Hello"})
        notification = Notification.objects.get()
        self.assertEqual(notification.user, self.user)
        self.assertEqual(notification.text, "Dana sent you a message.")
        self.assertEqual(notification.link, reverse("client_messages"))
        # An empty message is not sent, so it makes no notification.
        self.client.post(reverse("send_message", args=[self.user.id]), {"text": ""})
        # Dietitians see the unread number instead.
        self.client.force_login(self.user)
        self.client.post(reverse("send_message", args=[self.dietitian.id]), {"text": "Hi"})
        self.assertEqual(Notification.objects.count(), 1)

    def test_only_a_published_plan_makes_a_notification(self):
        self.send_plan("draft")
        self.assertEqual(self.get_texts(self.user), [])
        self.send_plan("publish")
        self.assertEqual(self.get_texts(self.user), ["Dana published a meal plan for you."])
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(Notification.objects.get().link).status_code, 200)

    def test_going_over_the_limit_is_told_once_per_day(self):
        self.set_limit(1500)
        self.log_meal(1)
        self.assertEqual(self.get_texts(self.user), [])
        self.log_meal(1)
        text = "You went over your calorie limit of 1,500 kcal."
        self.assertEqual(self.get_texts(self.user), [text])
        self.log_meal(1)
        self.assertEqual(len(self.get_texts(self.user)), 1)
        # On a new day, the user is told again.
        Notification.objects.update(created_at=timezone.now() - timedelta(days=1))
        self.log_meal(1)
        self.assertEqual(len(self.get_texts(self.user)), 2)
        self.assertEqual(self.get_texts(self.other_user), [])

    def test_calculated_target_is_used_without_a_dietitian_limit(self):
        self.log_meal(9)
        self.assertEqual(len(self.get_texts(self.user)), 1)

    def test_lower_limit_can_put_the_user_over_it(self):
        self.log_meal(1)
        # A limit for another day changes nothing today.
        self.set_limit(500, timezone.localdate() + timedelta(days=1))
        self.assertEqual(self.get_texts(self.user), [])
        self.set_limit(500)
        self.assertEqual(len(self.get_texts(self.user)), 1)

    def test_limit_works_for_a_client_without_a_finished_profile(self):
        self.user.profile.height_cm = None
        self.user.profile.save()
        self.set_limit(500)
        self.assertEqual(CalorieLimit.objects.count(), 1)

    def test_popover_shows_the_newest_five_of_this_user(self):
        for number in range(1, 7):
            Notification.objects.create(user=self.user, text=f"Note {number}.", link="/overview/")
        Notification.objects.create(user=self.other_user, text="Secret.", link="/overview/")
        self.client.force_login(self.user)
        for page in ["overview", "meals", "habits", "meal_plans", "my_dietitian",
                     "client_messages", "recipes_guides", "user_profile"]:
            response = self.client.get(reverse(page))
            shown = [notification.text for notification in response.context["notifications"]]
            self.assertEqual(shown, ["Note 6.", "Note 5.", "Note 4.", "Note 3.", "Note 2."])
            self.assertContains(response, "6 new notifications")
            self.assertContains(response, "has-notifications")
            self.assertNotContains(response, "Secret.")

    def test_page_without_notifications(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("overview"))
        self.assertContains(response, "No notifications yet")
        self.assertNotContains(response, "has-notifications")

    def test_opening_marks_only_the_own_shown_notifications(self):
        first = Notification.objects.create(user=self.user, text="First", link="/overview/")
        other = Notification.objects.create(user=self.other_user, text="Other", link="/overview/")
        # This one arrives after the page was loaded, so the user has not seen it.
        newer = Notification.objects.create(user=self.user, text="Newer", link="/overview/")
        self.client.force_login(self.user)
        address = reverse("mark_notifications_read")
        self.assertEqual(self.client.post(address, {"last_id": other.id}).status_code, 204)
        read = Notification.objects.filter(is_read=True)
        self.assertEqual(list(read), [first])
        self.assertEqual(self.client.post(address, {"last_id": "abc"}).status_code, 204)
        # Opening the address without POST, or without login, changes nothing.
        self.assertEqual(self.client.get(address).status_code, 405)
        self.client.logout()
        self.assertIn(reverse("login"), self.client.post(address, {"last_id": newer.id}).url)
        self.assertEqual(Notification.objects.filter(is_read=True).count(), 1)

    def test_pages_have_no_made_up_names(self):
        self.client.force_login(self.user)
        for page in ["overview", "meals", "habits", "meal_plans", "my_dietitian",
                     "client_messages", "recipes_guides", "user_profile"]:
            response = self.client.get(reverse(page))
            for name in ["Sarah", "Marcus", "Elena", "Julian", "Alex Morgan"]:
                self.assertNotContains(response, name)
