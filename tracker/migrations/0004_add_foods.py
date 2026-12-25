from django.db import migrations

# The first foods in the food database. The numbers are for one serving:
# name, category, serving, calories, protein, carbs, fat, image
FOODS = [
    ("Steamed white rice", "grains", "100 g", 130, "2.7", "28.2", "0.3", "images/meal-grain-bowl.jpg"),
    ("Boiled egg", "proteins", "egg", 78, "6.3", "0.6", "5.3", "images/meal-toast-egg.jpg"),
    ("Chicken curry", "proteins", "150 g", 180, "18.5", "6.2", "9.1", "images/meal-chicken-curry.jpg"),
    ("Whole wheat bread", "grains", "slice", 69, "3.6", "11.6", "0.9", "images/meal-toast-egg.jpg"),
    ("Banana", "produce", "medium banana", 105, "1.3", "27.0", "0.4", "images/meal-apple-nuts.jpg"),
    ("Hass Avocado", "produce", "100 g", 160, "2.0", "8.5", "14.7", "images/meal-toast-egg.jpg"),
    ("Grilled Chicken Breast", "proteins", "100 g", 165, "31.0", "0.0", "3.6", "images/meal-chicken-curry.jpg"),
    ("Steel Cut Oats", "grains", "100 g", 379, "13.2", "67.7", "6.5", "images/meal-oats.jpg"),
    ("Greek Yogurt (Non-fat)", "dairy", "100 g", 59, "10.0", "3.6", "0.4", "images/meal-oats.jpg"),
    ("Baby Spinach", "produce", "100 g", 23, "2.9", "3.6", "0.4", "images/meal-chickpea-greens.jpg"),
]


# Put the foods into the database.
def add_foods(apps, schema_editor):
    Food = apps.get_model("tracker", "Food")
    for name, category, serving, calories, protein, carbs, fat, image in FOODS:
        Food.objects.create(
            name=name, category=category, serving=serving, calories=calories,
            protein=protein, carbs=carbs, fat=fat, image=image,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("tracker", "0003_meals"),
    ]

    operations = [
        migrations.RunPython(add_foods, migrations.RunPython.noop),
    ]
