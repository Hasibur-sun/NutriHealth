from django.urls import path

from . import views

urlpatterns = [
    # Public pages
    path("", views.home, name="home"),
    path("register/", views.register, name="register"),
    path("login/", views.login_page, name="login"),
    path("logout/", views.logout_page, name="logout"),

    # Dietitian application
    path("dietitian/apply/", views.apply_dietitian, name="apply_dietitian"),
    path("dietitian/application-status/", views.application_status, name="application_status"),

    # Profile setup
    path("profile/step-1/", views.profile_step_1, name="profile_step_1"),
    path("profile/step-2/", views.profile_step_2, name="profile_step_2"),
    path("profile/step-3/", views.profile_step_3, name="profile_step_3"),

    # Meals
    path("meals/", views.meals, name="meals"),
    path("meals/<int:meal_id>/edit/", views.edit_meal, name="edit_meal"),
    path("meals/<int:meal_id>/delete/", views.delete_meal, name="delete_meal"),

    # Daily habits
    path("habits/", views.habits, name="habits"),
    path("habits/water/", views.add_water, name="add_water"),
    path("habits/sleep/", views.save_sleep, name="save_sleep"),
    path("habits/sleep-goal/", views.save_sleep_goal, name="save_sleep_goal"),
    path("habits/weight/", views.save_weight, name="save_weight"),

    # Meal plans and recipes
    path("meal-plans/", views.meal_plans, name="meal_plans"),
    path("recipes/", views.recipes_guides, name="recipes_guides"),

    # Messages. The last two are used by both the client and the dietitian.
    path("messages/", views.client_messages, name="client_messages"),
    path("messages/<int:person_id>/send/", views.send_message, name="send_message"),
    path("messages/<int:person_id>/new/", views.new_messages, name="new_messages"),

    # User dashboard
    path("overview/", views.overview, name="overview"),

    # Dietitian workspace
    path("dietitian/dashboard/", views.dietitian_dashboard, name="dietitian_dashboard"),
    path("dietitian/clients/", views.clients, name="clients"),
    path("dietitian/clients/<int:client_id>/", views.client_details, name="client_details"),
    path("dietitian/clients/<int:client_id>/limit/", views.save_calorie_limit, name="save_calorie_limit"),
    path("dietitian/meal-plans/", views.dietitian_meal_plans, name="dietitian_meal_plans"),
    path("dietitian/meal-plans/<int:client_id>/", views.plan_builder, name="plan_builder"),
    path("dietitian/messages/", views.dietitian_messages, name="dietitian_messages"),
    path("dietitian/messages/<int:client_id>/", views.dietitian_conversation, name="dietitian_conversation"),
    path("dietitian/resources/", views.resources, name="resources"),

    # Admin
    path("admin/", views.admin_dashboard, name="admin_dashboard"),
    path("admin/users/add/", views.add_user, name="add_user"),
    path("admin/users/<int:user_id>/status/", views.change_user_status, name="change_user_status"),
    path("admin/foods/add/", views.add_food, name="add_food"),
    path("admin/foods/<int:food_id>/delete/", views.delete_food, name="delete_food"),
    path("admin/users/<int:user_id>/dietitian/", views.assign_dietitian, name="assign_dietitian"),
    path("admin/dietitians/<int:dietitian_id>/review/", views.review_dietitian, name="review_dietitian"),
]
