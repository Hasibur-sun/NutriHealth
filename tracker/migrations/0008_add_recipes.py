from django.db import migrations

# The first recipes. The numbers are approximate values for one serving:
# title, category, serving, calories, protein, carbs, fat, preparation minutes,
# cooking minutes, vegetarian, image, ingredients, instructions, allergens
RECIPES = [
    ("Berry oats with almond milk", "breakfast", "1 bowl", 250, 8, 38, 7, 5, 10, True,
     "images/meal-oats.jpg",
     "Rolled oats: 1/2 cup\nAlmond milk: 1 cup\nMixed berries: 1/2 cup",
     "Combine the oats and almond milk in a small pan.\n"
     "Simmer gently and stir until the oats are soft.\nTop with the berries.",
     "Contains almonds. Oats may contain gluten."),
    ("Seeded toast with egg", "breakfast", "1 serving", 160, 11, 16, 5, 5, 5, True,
     "images/meal-toast-egg.jpg",
     "Seeded whole-grain bread: 1 slice\nEgg: 1\nLeafy greens: 1 handful",
     "Toast the bread.\nPoach the egg until the white is firm.\n"
     "Put the greens and the egg on the toast.",
     "Contains egg, wheat (gluten) and seeds."),
    ("Roasted quinoa and vegetable bowl", "lunch", "1 bowl", 440, 14, 64, 16, 10, 25, True,
     "images/meal-grain-bowl.jpg",
     "Cooked quinoa: 1 cup\nMixed vegetables: 1 cup\nTahini: 1 tablespoon",
     "Roast the vegetables at 200°C until they are soft.\n"
     "Put the quinoa in a bowl and add the vegetables.\nPour the tahini over the bowl.",
     "Contains sesame."),
    ("Lemon greens with chickpeas", "lunch", "1 side", 180, 9, 24, 5, 10, 0, True,
     "images/meal-chickpea-greens.jpg",
     "Leafy greens: 2 cups\nCooked chickpeas: 1/2 cup\nLemon juice: 1 tablespoon\n"
     "Olive oil: 1 teaspoon",
     "Rinse the chickpeas.\nMix the greens and chickpeas with the lemon juice and olive oil.",
     "No common allergens. Check the product labels."),
    ("Chicken curry with rice", "lunch", "1 plate", 310, 21, 34, 9, 10, 30, False,
     "images/meal-chicken-curry.jpg",
     "Chicken curry: 150 g\nSteamed white rice: 100 g",
     "Cook the chicken in the curry sauce until it is done.\nServe it with the steamed rice.",
     "Check the curry paste for mustard, nuts and milk."),
    ("Herb-roasted salmon plate", "dinner", "1 plate", 360, 32, 34, 12, 10, 20, False,
     "images/meal-herb-salmon.jpg",
     "Salmon fillet: 1\nCooked brown rice: 1/2 cup\nGreen vegetables: 1 cup\nFresh herbs: to taste",
     "Season the salmon with the herbs.\nRoast it at 200°C until it is cooked through.\n"
     "Serve it with the brown rice and steamed vegetables.",
     "Contains fish."),
    ("Lentil and vegetable soup", "dinner", "1 bowl", 220, 14, 28, 4, 10, 30, True,
     "images/meal-lentil-soup.jpg",
     "Lentils: 1/2 cup\nCarrots: 1\nVegetable broth: 2 cups\nFresh herbs: to taste",
     "Cut the carrots into small pieces.\n"
     "Simmer the lentils and carrots in the broth until they are soft.\nAdd the fresh herbs.",
     "The broth may contain celery. Check the product label."),
    ("Apple slices with almond butter", "snack", "1 snack", 150, 4, 19, 8, 5, 0, True,
     "images/meal-apple-nuts.jpg",
     "Apple: 1 small\nAlmond butter: 1 tablespoon",
     "Slice the apple.\nServe it with the almond butter.",
     "Contains almonds."),
    ("Banana with Greek yogurt", "snack", "1 bowl", 160, 11, 31, 1, 5, 0, True,
     "images/meal-oats.jpg",
     "Banana: 1\nNon-fat Greek yogurt: 100 g",
     "Slice the banana.\nPut it on the yogurt.",
     "Contains milk."),
]


# Put the recipes into the database.
def add_recipes(apps, schema_editor):
    Recipe = apps.get_model("tracker", "Recipe")
    for recipe in RECIPES:
        Recipe.objects.create(
            title=recipe[0], category=recipe[1], serving=recipe[2], calories=recipe[3],
            protein=recipe[4], carbs=recipe[5], fat=recipe[6],
            prep_minutes=recipe[7], cook_minutes=recipe[8], is_vegetarian=recipe[9],
            static_image=recipe[10], ingredients=recipe[11],
            instructions=recipe[12], allergens=recipe[13],
        )


class Migration(migrations.Migration):

    dependencies = [
        ("tracker", "0007_recipes_and_plans"),
    ]

    operations = [
        migrations.RunPython(add_recipes, migrations.RunPython.noop),
    ]
