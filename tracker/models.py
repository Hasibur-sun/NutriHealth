from datetime import timedelta

from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.templatetags.static import static
from django.utils import timezone


# One account in NutriHealth. AbstractUser already gives us the username,
# hashed password, first name and last name. We add a unique email and a role.
class User(AbstractUser):
    ROLE_CHOICES = [
        ("user", "User"),
        ("dietitian", "Dietitian"),
        ("admin", "Admin"),
    ]

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="user")

    # The createsuperuser command also asks for these fields.
    REQUIRED_FIELDS = ["email", "role"]

    # Show the email and role when a user is printed.
    def __str__(self):
        return f"{self.email} ({self.role})"


# The answers from the 3-step profile setup. Each user has one profile.
# Fields can be empty because the user fills them in one step at a time.
class Profile(models.Model):
    SEX_CHOICES = [("female", "Female"), ("male", "Male")]
    ACTIVITY_CHOICES = [
        ("sedentary", "Mostly sitting"),
        ("light", "Lightly active"),
        ("moderate", "Moderately active"),
        ("high", "Very active"),
    ]
    EATING_CHOICES = [
        ("no-preference", "No preference"),
        ("omnivore", "Omnivore"),
        ("vegetarian", "Vegetarian"),
        ("vegan", "Vegan"),
        ("pescatarian", "Pescatarian"),
        ("other", "Other"),
    ]
    MEALS_CHOICES = [
        ("2", "Usually 2"),
        ("3", "Usually 3"),
        ("4", "Usually 4"),
        ("5-plus", "5 or more"),
    ]
    GOAL_CHOICES = [
        ("lose-weight", "Lose weight"),
        ("maintain", "Maintain weight"),
        ("gain-weight", "Gain weight"),
        ("healthier-habits", "Build healthier habits"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE)

    # Step 1: about you
    date_of_birth = models.DateField(null=True)
    sex = models.CharField(max_length=10, choices=SEX_CHOICES)
    height_cm = models.DecimalField(
        max_digits=4, decimal_places=1, null=True,
        validators=[MinValueValidator(50), MaxValueValidator(300)],
    )
    weight_kg = models.DecimalField(
        max_digits=4, decimal_places=1, null=True,
        validators=[MinValueValidator(20), MaxValueValidator(500)],
    )

    # Step 2: your lifestyle
    activity_level = models.CharField(max_length=20, choices=ACTIVITY_CHOICES)
    eating_style = models.CharField(max_length=20, choices=EATING_CHOICES)
    meals_per_day = models.CharField(max_length=10, choices=MEALS_CHOICES)

    # Step 3: your balance
    primary_goal = models.CharField(max_length=20, choices=GOAL_CHOICES)
    focus_balanced_meals = models.BooleanField(default=False)
    focus_water = models.BooleanField(default=False)
    focus_regular_meals = models.BooleanField(default=False)
    focus_track_meals = models.BooleanField(default=False)

    # The user can change this on the habits page.
    sleep_goal_hours = models.PositiveSmallIntegerField(
        default=8, validators=[MinValueValidator(1), MaxValueValidator(24)]
    )

    # The user can write these on the profile page. The dietitian sees them.
    dietary_notes = models.TextField(max_length=500, blank=True)

    # Which reminders the user wants to get.
    remind_water = models.BooleanField(default=True)
    remind_meals = models.BooleanField(default=True)
    remind_appointments = models.BooleanField(default=True)

    # The admin assigns the dietitian. If the dietitian is deleted, this becomes empty.
    # related_name is the name for the other direction: dietitian.client_profiles
    dietitian = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="client_profiles",
    )

    # Show whose profile this is.
    def __str__(self):
        return f"Profile of {self.user.email}"


# Extra details about a dietitian, including the admin's decision.
class DietitianProfile(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    registration_number = models.CharField(max_length=50)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")

    # These come from the "Apply for dietitian access" form on the login page.
    specialty = models.CharField(max_length=100, blank=True)
    experience_years = models.PositiveSmallIntegerField(null=True, blank=True)
    institution = models.CharField(max_length=150, blank=True)

    # Show the dietitian and their status.
    def __str__(self):
        return f"{self.user.email} ({self.status})"


# One food in the food database. The numbers are for one serving.
class Food(models.Model):
    CATEGORY_CHOICES = [
        ("grains", "Grains"),
        ("proteins", "Proteins"),
        ("produce", "Produce"),
        ("dairy", "Dairy"),
    ]

    name = models.CharField(max_length=100, unique=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    serving = models.CharField(max_length=50)
    calories = models.PositiveIntegerField()
    protein = models.DecimalField(max_digits=5, decimal_places=1)
    carbs = models.DecimalField(max_digits=5, decimal_places=1)
    fat = models.DecimalField(max_digits=5, decimal_places=1)
    # Path of the picture inside the static folder.
    image = models.CharField(max_length=100, default="images/meal-grain-bowl.jpg")

    # Show the food name.
    def __str__(self):
        return self.name


# One meal that a user logged, for example today's lunch.
class Meal(models.Model):
    MEAL_TYPE_CHOICES = [
        ("breakfast", "Breakfast"),
        ("lunch", "Lunch"),
        ("snack", "Snack"),
        ("dinner", "Dinner"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    meal_type = models.CharField(max_length=20, choices=MEAL_TYPE_CHOICES)
    eaten_at = models.DateTimeField(default=timezone.now)

    # Show the meal type and its owner.
    def __str__(self):
        return f"{self.meal_type} of {self.user.email}"


# One food inside a meal, with the number of servings.
class MealItem(models.Model):
    meal = models.ForeignKey(Meal, on_delete=models.CASCADE)
    # PROTECT: a food cannot be deleted while a logged meal still uses it.
    food = models.ForeignKey(Food, on_delete=models.PROTECT)
    servings = models.PositiveIntegerField(default=1)

    # Show the servings and the food name.
    def __str__(self):
        return f"{self.servings} x {self.food.name}"


# One drink of water.
class WaterEntry(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    amount_ml = models.PositiveIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5000)]
    )
    drunk_at = models.DateTimeField()

    # Show the amount and its owner.
    def __str__(self):
        return f"{self.amount_ml} ml by {self.user.email}"


# One night of sleep. The date is the day the user woke up.
class SleepEntry(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    date = models.DateField()
    bedtime = models.TimeField()
    wake_time = models.TimeField()

    class Meta:
        # Only one night for each user and date.
        constraints = [
            models.UniqueConstraint(fields=["user", "date"], name="one_sleep_per_day")
        ]

    # Return the sleep length in minutes, also when the night passes midnight.
    def get_minutes(self):
        start = self.bedtime.hour * 60 + self.bedtime.minute
        end = self.wake_time.hour * 60 + self.wake_time.minute
        return (end - start) % (24 * 60)

    # Show the date and its owner.
    def __str__(self):
        return f"Sleep on {self.date} by {self.user.email}"


# The body weight of a user on one date.
class WeightEntry(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    date = models.DateField()
    weight_kg = models.DecimalField(
        max_digits=4, decimal_places=1,
        validators=[MinValueValidator(20), MaxValueValidator(500)],
    )

    class Meta:
        # Only one weight for each user and date.
        constraints = [
            models.UniqueConstraint(fields=["user", "date"], name="one_weight_per_day")
        ]

    # Show the weight, date and owner.
    def __str__(self):
        return f"{self.weight_kg} kg on {self.date} by {self.user.email}"


# The most calories a client should eat on one date. A dietitian sets it.
class CalorieLimit(models.Model):
    client = models.ForeignKey(User, on_delete=models.CASCADE)
    date = models.DateField()
    calories = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(10000)]
    )

    # One client can have only one limit for each date.
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["client", "date"], name="one_limit_per_day")
        ]

    # Show the client, the date and the limit.
    def __str__(self):
        return f"{self.client.email}: {self.calories} kcal on {self.date}"


# One recipe. Dietitians add recipes, and the meal plans use them.
class Recipe(models.Model):
    title = models.CharField(max_length=100)
    category = models.CharField(max_length=10, choices=Meal.MEAL_TYPE_CHOICES)
    # One ingredient per line, and one step per line.
    ingredients = models.TextField()
    instructions = models.TextField()
    serving = models.CharField(max_length=40)
    allergens = models.TextField()
    is_vegetarian = models.BooleanField(default=False)

    # The numbers are for one serving. The recipe form only asks for the
    # calories, so the other numbers can be empty.
    calories = models.PositiveSmallIntegerField(validators=[MaxValueValidator(5000)])
    protein = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    carbs = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    fat = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    prep_minutes = models.PositiveSmallIntegerField(null=True, blank=True)
    cook_minutes = models.PositiveSmallIntegerField(null=True, blank=True)

    # Uploaded recipes have a photo. The starter recipes use an image from static/.
    photo = models.FileField(upload_to="recipes/", blank=True)
    static_image = models.CharField(max_length=100, blank=True)

    # Empty for the starter recipes.
    dietitian = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    # Show the title when a recipe is printed.
    def __str__(self):
        return self.title

    # Return the address of the picture.
    def get_image_url(self):
        if self.photo:
            return self.photo.url
        return static(self.static_image)

    # Return the name of the dietitian who added the recipe.
    def get_author(self):
        if self.dietitian:
            return self.dietitian.get_full_name() or self.dietitian.email
        return "NutriHealth dietitian team"

    # Return the preparation and cooking time together, or None if it is unknown.
    def get_total_minutes(self):
        if self.prep_minutes is None or self.cook_minutes is None:
            return None
        return self.prep_minutes + self.cook_minutes

    # Turn "Rolled oats: 1/2 cup" lines into a list with a name and an amount.
    def get_ingredients(self):
        ingredients = []
        for line in self.ingredients.splitlines():
            name, _, amount = line.partition(":")
            if name.strip():
                ingredients.append({"name": name.strip(), "amount": amount.strip()})
        return ingredients

    # Return the ingredient names in one sentence.
    def get_summary(self):
        return ", ".join(item["name"] for item in self.get_ingredients())

    # Return the steps as a list, without empty lines.
    def get_steps(self):
        return [line.strip() for line in self.instructions.splitlines() if line.strip()]


# A plan of 7 days for one client. The client only sees published plans.
class MealPlan(models.Model):
    STATUS_CHOICES = [("draft", "Draft"), ("published", "Published")]

    client = models.ForeignKey(User, on_delete=models.CASCADE, related_name="meal_plans")
    # The dietitian who saved the plan last.
    dietitian = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="written_plans"
    )
    start_date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="draft")
    notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    # One client cannot have two plans that start on the same date.
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["client", "start_date"], name="one_plan_per_start")
        ]

    # Show the client and the start date.
    def __str__(self):
        return f"Plan of {self.client.email} from {self.start_date}"

    # Return the last of the 7 days.
    def get_end_date(self):
        return self.start_date + timedelta(days=6)

    # Return the name of the dietitian who prepared the plan.
    def get_author(self):
        if self.dietitian:
            return self.dietitian.get_full_name() or self.dietitian.email
        return "NutriHealth dietitian team"


# One recipe in a plan, for example day 3, lunch, chicken curry.
class MealPlanItem(models.Model):
    plan = models.ForeignKey(MealPlan, on_delete=models.CASCADE)
    day_number = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(7)]
    )
    meal_type = models.CharField(max_length=10, choices=Meal.MEAL_TYPE_CHOICES)
    # A recipe that is used in a plan cannot be deleted.
    recipe = models.ForeignKey(Recipe, on_delete=models.PROTECT)

    # Show the day, the meal and the recipe.
    def __str__(self):
        return f"Day {self.day_number} {self.meal_type}: {self.recipe.title}"


# One message between a client and their dietitian.
class Message(models.Model):
    # Only recommendations from a dietitian have a category.
    CATEGORY_CHOICES = [
        ("diet", "Diet"),
        ("exercise", "Exercise"),
        ("sleep", "Sleep"),
        ("hydration", "Hydration"),
    ]

    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_messages")
    receiver = models.ForeignKey(User, on_delete=models.CASCADE, related_name="received_messages")
    text = models.TextField(max_length=2000)
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    is_read = models.BooleanField(default=False)

    # Show who wrote to whom.
    def __str__(self):
        return f"Message from {self.sender.email} to {self.receiver.email}"


# One notification for a user, shown in the popover at the top of the page.
class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    text = models.CharField(max_length=255)
    # The address of the page that the notification is about.
    link = models.CharField(max_length=200)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    # Show the owner and the text.
    def __str__(self):
        return f"{self.user.email}: {self.text}"


# One food that a user saved in the "Favorites" tab of the meal logger.
class FavoriteFood(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    food = models.ForeignKey(Food, on_delete=models.CASCADE)

    # The same user cannot save the same food twice.
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "food"], name="one_favorite_per_food")
        ]

    # Show the owner and the food.
    def __str__(self):
        return f"{self.user.email}: {self.food.name}"
