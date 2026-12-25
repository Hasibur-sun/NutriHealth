from datetime import timedelta
from math import ceil

from django.utils import timezone

from .meal_plans import get_current_plan
from .models import Meal, Profile
from .nutrition import get_age, get_calorie_limit, get_day_totals, get_meal_groups

# Functions that collect the clients of a dietitian. The dietitian views use them.

# Each goal from the profile setup belongs to one filter button on the clients page.
# The values are: the text, the CSS class of the row and the CSS class of the label.
GOAL_GROUPS = {
    "lose-weight": ("Weight Management", "weight-client", "sage"),
    "maintain": ("Weight Management", "weight-client", "sage"),
    "gain-weight": ("Strength & Fitness", "fitness-client", "amber"),
    "healthier-habits": ("General Wellness", "wellness-client", "lavender"),
}

# The label colour of each meal type.
MEAL_COLOURS = {"breakfast": "sage", "lunch": "amber", "snack": "lavender", "dinner": "amber"}


# Collect the details that both client pages show about one client.
def get_client_info(profile):
    # A client who has not finished the profile setup has no goal yet.
    goal, row_class, colour = GOAL_GROUPS.get(
        profile.primary_goal, ("Not reported", "", "lavender")
    )
    return {
        "user": profile.user,
        "profile": profile,
        "name": profile.user.get_full_name() or profile.user.email,
        "number": f"#{profile.user.id:03d}",
        "age": get_age(profile.date_of_birth) if profile.date_of_birth else None,
        "goal": goal,
        "row_class": row_class,
        "colour": colour,
        "has_plan": get_current_plan(profile.user) is not None,
    }


# Count the clients who have a published meal plan.
def count_clients_with_plan(clients):
    return len([client for client in clients if client["has_plan"]])


# Return all clients of one dietitian.
def get_clients(dietitian):
    profiles = Profile.objects.filter(dietitian=dietitian, user__role="user", user__is_active=True)
    return [get_client_info(profile) for profile in profiles.order_by("user_id")]


# Keep only the clients whose name or client ID contains the search text.
def search_clients(clients, text):
    text = text.strip().lower()
    return [
        client for client in clients
        if text in client["name"].lower() or text in client["number"]
    ]


# Return the meals of a client on one day, earliest first.
def get_meal_rows(client, day):
    rows = []
    for group in get_meal_groups(client, day):
        for row in group["rows"]:
            rows.append({
                "label": group["label"],
                "image": group["image"],
                "colour": MEAL_COLOURS[group["type"]],
                "names": row["names"],
                "calories": row["totals"]["calories"],
                "eaten_at": row["meal"].eaten_at,
            })
    return sorted(rows, key=lambda row: row["eaten_at"])


# Return how far to the right each weight is, in percent of the chart width.
# Example: weights on day 1, day 6 and day 11 are at 0%, 50% and 100%.
def get_chart_positions(entries):
    total_days = (entries[-1].date - entries[0].date).days
    if total_days == 0:
        return [0]
    positions = [(entry.date - entries[0].date).days / total_days * 100 for entry in entries]
    gaps = [positions[i + 1] - positions[i] for i in range(len(positions) - 1)]
    # Use equal steps if two dates would be written over each other.
    if min(gaps) < 15:
        positions = [i / (len(entries) - 1) * 100 for i in range(len(entries))]
    return positions


# Prepare the weight chart: the axis labels, the points and the CSS positions.
# x is how far to the right a point is, and y is how far down it is, in percent.
# Example with the weights 60.0 and 59.5:
#   step = 0.5 and top = 60.5, so the axis labels are 60.5, 60.0, 59.5, 59.0, 58.5.
#   60.0 is 1 of the 4 steps below the top, so y = 25%. 59.5 is 2 steps below, so y = 50%.
def get_weight_graph(entries):
    weights = [float(entry.weight_kg) for entry in entries]
    # There are 4 steps of 0.5 kg. The steps are bigger if the weights differ more.
    step = 0.5 * max(1, ceil(max(weights) - min(weights)))
    # Keep one empty step above the highest weight.
    top = ceil(max(weights) / step) * step + step

    style = ""
    names = ["one", "two", "three", "four"]
    points = []
    for i, x in enumerate(get_chart_positions(entries)):
        # The distance from the top, divided by the height of the whole chart.
        y = (top - weights[i]) / (4 * step) * 100
        # The CSS reads the positions from --x1, --y1, --x2, --y2 and so on.
        style += f"--x{i + 1}:{x:.3f}%; --y{i + 1}:{y:.3f}%; "
        points.append({"name": names[i], "entry": entries[i]})
    # The CSS always needs 4 points, so repeat the last one when there are fewer.
    for i in range(len(entries), 4):
        style += f"--x{i + 1}:{x:.3f}%; --y{i + 1}:{y:.3f}%; "
    return {"axis": [top - step * i for i in range(5)], "points": points, "style": style}


# Collect the first weight, the newest weight, the change and the chart.
def get_weight_history(client):
    entries = list(client.weightentry_set.order_by("date"))
    if not entries:
        return None
    first = entries[0]
    latest = entries[-1]
    return {
        "first": first,
        "latest": latest,
        # +.1f always writes + or -.
        "change": f"{latest.weight_kg - first.weight_kg:+.1f} kg",
        # The chart in the design has room for 4 weights, so show the newest 4.
        "graph": get_weight_graph(entries[-4:]),
    }


# Return the clients who need attention today, with the reason.
def get_review_queue(clients):
    today = timezone.localdate()
    queue = []
    for client in clients:
        limit = get_calorie_limit(client["user"], today)
        if limit is None:
            queue.append({"client": client, "reason": "No calorie limit today", "over": False})
        elif get_day_totals(client["user"], today)["calories"] > limit.calories:
            queue.append({"client": client, "reason": "Over today's limit", "over": True})
    # Clients over their limit come first.
    return sorted(queue, key=lambda row: not row["over"])


# Return the newest meals of the clients from today and yesterday.
def get_recent_meals(dietitian):
    today = timezone.localdate()
    meals = Meal.objects.filter(
        user__profile__dietitian=dietitian,
        user__is_active=True,
        eaten_at__date__range=(today - timedelta(days=1), today),
    )
    return meals.select_related("user").order_by("-eaten_at")[:3]
