from datetime import date

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.validators import FileExtensionValidator
from django.utils import timezone

from .models import (
    CalorieLimit,
    Food,
    Meal,
    MealPlan,
    Message,
    Profile,
    Recipe,
    SleepEntry,
    User,
    WaterEntry,
    WeightEntry,
)

# The templates write the HTML inputs by hand to keep the original design.
# These forms check the data that the inputs send.


# Return the email in small letters. The same email cannot be used twice.
# A user who edits the profile may keep the old email, so own_id is skipped.
def check_new_email(email, own_id=None):
    email = email.lower()
    if User.objects.filter(email__iexact=email).exclude(id=own_id).exists():
        raise forms.ValidationError("An account with this email already exists.")
    return email


# A date of birth cannot be in the future or before 1900.
def check_date_of_birth(date_of_birth):
    if date_of_birth and date_of_birth.year < 1900:
        raise forms.ValidationError("Enter a date of birth from 1900 or later.")
    if date_of_birth and date_of_birth > date.today():
        raise forms.ValidationError("Date of birth cannot be in the future.")
    return date_of_birth


# Checks the "Create account" form for normal users.
class RegisterForm(forms.Form):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=150)
    password = forms.CharField(strip=False)
    confirm_password = forms.CharField(strip=False)
    terms = forms.BooleanField(
        error_messages={"required": "Please agree to the Terms and Privacy Policy."}
    )

    # Save emails in small letters and do not allow the same email twice.
    def clean_email(self):
        return check_new_email(self.cleaned_data["email"])

    # Use Django's password rules (length, common passwords and so on).
    def clean_password(self):
        password = self.cleaned_data["password"]
        validate_password(password)
        return password

    # Check that both passwords are the same.
    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")
        if password and confirm_password and password != confirm_password:
            raise forms.ValidationError("The two passwords do not match.")
        return cleaned_data


# Same as RegisterForm, plus the professional registration number.
class DietitianRegisterForm(RegisterForm):
    professional_id = forms.CharField(max_length=50)


# Checks the login form.
class LoginForm(forms.Form):
    email = forms.EmailField()
    password = forms.CharField(strip=False)
    remember = forms.BooleanField(required=False)


# Checks the "Apply for dietitian access" form on the login page.
class DietitianApplicationForm(forms.Form):
    specialty = forms.CharField(max_length=100)
    experience = forms.IntegerField(min_value=0, max_value=80)
    email = forms.EmailField()
    institution = forms.CharField(max_length=150)


# Profile setup step 1: about you.
class ProfileStep1Form(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["date_of_birth", "sex", "height_cm", "weight_kg"]
        widgets = {
            "date_of_birth": forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "date", "id": "date-of-birth", "autocomplete": "bday"},
            ),
        }

    # Use the shared rule above.
    def clean_date_of_birth(self):
        return check_date_of_birth(self.cleaned_data["date_of_birth"])


# Profile setup step 2: your lifestyle.
class ProfileStep2Form(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["activity_level", "eating_style", "meals_per_day"]


# Profile setup step 3: your balance.
class ProfileStep3Form(forms.ModelForm):
    class Meta:
        model = Profile
        fields = [
            "primary_goal",
            "focus_balanced_meals",
            "focus_water",
            "focus_regular_meals",
            "focus_track_meals",
        ]


# Checks the meal type in the meal logger.
class MealForm(forms.ModelForm):
    class Meta:
        model = Meal
        fields = ["meal_type"]


# Checks a water entry. The quick add buttons do not send a time.
class WaterForm(forms.ModelForm):
    time = forms.TimeField(required=False)

    class Meta:
        model = WaterEntry
        fields = ["amount_ml"]


# Checks which dietitian the admin assigns to a user. Empty means "Unassigned".
class AssignDietitianForm(forms.ModelForm):
    # Only approved dietitians can be chosen.
    dietitian = forms.ModelChoiceField(
        queryset=User.objects.filter(role="dietitian", dietitianprofile__status="approved"),
        required=False,
    )

    class Meta:
        model = Profile
        fields = ["dietitian"]


# Checks the "Add User" form of the admin. The goal and the dietitian can be empty.
class AddUserForm(forms.Form):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=150)
    goal = forms.ChoiceField(choices=[("", "")] + Profile.GOAL_CHOICES, required=False)
    dietitian = forms.ModelChoiceField(
        queryset=User.objects.filter(role="dietitian", dietitianprofile__status="approved"),
        required=False,
    )

    # Do not allow the same email twice.
    def clean_email(self):
        return check_new_email(self.cleaned_data["email"])


# Checks the "Add Food Item" form of the admin. The numbers are for one serving.
class FoodForm(forms.ModelForm):
    # The admin types the category, so it is normal text here.
    category = forms.CharField()
    calories = forms.IntegerField(min_value=0, max_value=5000)
    protein = forms.DecimalField(min_value=0, max_value=999, decimal_places=1)
    carbs = forms.DecimalField(min_value=0, max_value=999, decimal_places=1)
    fat = forms.DecimalField(min_value=0, max_value=999, decimal_places=1)

    class Meta:
        model = Food
        fields = ["name", "category", "serving", "calories", "protein", "carbs", "fat"]

    # "banana" and "Banana" are the same food.
    def clean_name(self):
        name = self.cleaned_data["name"]
        if Food.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError("This food is already in the list.")
        return name

    # Turn the typed category, such as "Grains", into its value "grains".
    def clean_category(self):
        text = self.cleaned_data["category"].lower()
        for value, label in Food.CATEGORY_CHOICES:
            if text == label.lower():
                return value
        labels = ", ".join(label for value, label in Food.CATEGORY_CHOICES)
        raise forms.ValidationError(f"Choose one of these: {labels}.")


# Checks the date and the calories of a daily limit.
class CalorieLimitForm(forms.ModelForm):
    class Meta:
        model = CalorieLimit
        fields = ["date", "calories"]

    # Future dates are fine, because a dietitian can plan ahead.
    def clean_date(self):
        day = self.cleaned_data["date"]
        if day.year < 2000:
            raise forms.ValidationError("Choose a date from the year 2000 or later.")
        return day


# Checks the bedtime and wake time.
class SleepForm(forms.ModelForm):
    class Meta:
        model = SleepEntry
        fields = ["bedtime", "wake_time"]

    # The two times cannot be the same.
    def clean(self):
        cleaned_data = super().clean()
        bedtime = cleaned_data.get("bedtime")
        if bedtime and bedtime == cleaned_data.get("wake_time"):
            raise forms.ValidationError("Bedtime and wake time cannot be the same.")
        return cleaned_data


# Checks the sleep goal.
class SleepGoalForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["sleep_goal_hours"]


# Checks a weight entry.
class WeightForm(forms.ModelForm):
    class Meta:
        model = WeightEntry
        fields = ["weight_kg", "date"]

    # A weight cannot be saved for a future date or a very old date.
    def clean_date(self):
        day = self.cleaned_data["date"]
        if day.year < 2000:
            raise forms.ValidationError("Choose a date from the year 2000 or later.")
        if day > timezone.localdate():
            raise forms.ValidationError("The date cannot be in the future.")
        return day


# Return True if the first bytes of the file belong to a PNG, JPEG or WebP picture.
def is_picture(photo):
    start = photo.read(12)
    photo.seek(0)
    is_webp = start[:4] == b"RIFF" and start[8:] == b"WEBP"
    return start.startswith(b"\x89PNG") or start.startswith(b"\xff\xd8\xff") or is_webp


# Checks the recipe form on the dietitian's Resources page.
class RecipeForm(forms.ModelForm):
    photo = forms.FileField(
        validators=[FileExtensionValidator(["png", "jpg", "jpeg", "webp"])]
    )

    class Meta:
        model = Recipe
        fields = [
            "title", "category", "ingredients", "instructions",
            "serving", "calories", "allergens", "photo",
        ]

    # The plan page puts this text inside CSS quotes, so remove quotes and backslashes.
    def clean_serving(self):
        serving = self.cleaned_data["serving"].replace('"', "").replace("\\", "")
        serving = " ".join(serving.split())
        if not serving:
            raise forms.ValidationError("Enter a serving size.")
        return serving

    # The photo must be a real picture and not too big.
    def clean_photo(self):
        photo = self.cleaned_data["photo"]
        if photo.size > 5 * 1024 * 1024:
            raise forms.ValidationError("The photo cannot be bigger than 5 MB.")
        if not is_picture(photo):
            raise forms.ValidationError("The photo must be a PNG, JPEG or WebP picture.")
        return photo


# Checks the start date and the notes of a meal plan.
class MealPlanForm(forms.ModelForm):
    class Meta:
        model = MealPlan
        fields = ["start_date", "notes"]

    # Old plans are not useful, so only accept normal dates.
    def clean_start_date(self):
        start_date = self.cleaned_data["start_date"]
        if not 2000 <= start_date.year <= 2100:
            raise forms.ValidationError("Choose a start date between 2000 and 2100.")
        return start_date


# Checks one message. The category is only used for recommendations.
class MessageForm(forms.ModelForm):
    text = forms.CharField()

    class Meta:
        model = Message
        fields = ["text", "category"]

    # Browsers send a new line as two characters, so make it one before counting.
    def clean_text(self):
        text = self.cleaned_data["text"].replace("\r\n", "\n")
        if len(text) > 2000:
            raise forms.ValidationError("The message cannot be longer than 2000 characters.")
        return text


# Checks "Personal details" on the profile page.
class PersonalDetailsForm(forms.Form):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=150)
    date_of_birth = forms.DateField()

    # Remember who is editing, so the user can keep the same email.
    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    # Do not allow the email of another account.
    def clean_email(self):
        return check_new_email(self.cleaned_data["email"], self.user.id)

    # Use the shared rule above.
    def clean_date_of_birth(self):
        return check_date_of_birth(self.cleaned_data["date_of_birth"])


# Checks "Health profile" on the profile page.
class HealthProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["height_cm", "weight_kg", "activity_level", "primary_goal", "dietary_notes"]


# Checks "Preferences & reminders" on the profile page.
class PreferencesForm(forms.ModelForm):
    units = forms.CharField()

    class Meta:
        model = Profile
        fields = ["remind_water", "remind_meals", "remind_appointments"]

    # All pages use metric units, so do not pretend that imperial units work.
    def clean_units(self):
        if self.cleaned_data["units"] != "metric":
            raise forms.ValidationError("Only metric units (kg, cm, ml) are available.")
        return "metric"
