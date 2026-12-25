# NutriHealth

University Web Programming project. The frontend (HTML, CSS, small inline
JavaScript) is finished; we are building the backend step by step.
Read the project files before changing anything.

## Stack
- HTML, CSS, plain JavaScript, Python, Django 5.2, SQLite.
- Do not add React, Django REST Framework, Docker or other extra libraries.

## Code rules (the student must explain this code to a teacher)
- Write simple, beginner-level code with clear names.
- Use function-based views, Django templates, Django forms and the Django ORM.
- Do not use class-based views, signals, custom managers or clever shortcuts.
- Keep functions short, with a short comment on each one saying what it does.
- Use JavaScript only where it is needed.
- Use one Django app called "tracker" unless there is a strong reason not to.

## Project rules
- Keep the design, colours, navigation names and responsive layout.
- Move HTML into templates/ and CSS and images into static/.
- Put shared sidebars and headers in base templates.
- Use {% url %} and {% static %}, and {% csrf_token %} in every POST form.
- Use Django's built-in login and password hashing.
- Roles are user, dietitian and admin. Read the role from the database, never
  from the login page selector. Nobody can register as an admin.
- Check permissions in the views. Users see only their own data, and dietitians
  see only their own clients.
- Keep db.sqlite3, .env and the virtual environment in .gitignore.

## Design rules: THE DESIGN IS FINAL, DO NOT CHANGE IT
Every page must look exactly the same as the original frontend on desktop,
tablet and mobile.

Do not:
- change colours, fonts, spacing, sizes, layout, icons, images or animations
- edit, rewrite, rename or "clean up" the existing CSS or class names
- add Bootstrap, Tailwind or any other CSS library
- redesign, simplify, remove or reorder any section
- change headings, button text or navigation names

Only these changes are allowed:
- move files into templates/ and static/, and fix their paths
- put repeated HTML, such as the sidebar, into a base template if the page looks
  the same
- replace links with {% url %} and files with {% static %}
- add form method, name attributes and {% csrf_token %}
- replace sample data with real data inside the SAME HTML and classes
- change JavaScript only to connect it to Django

Also:
- Give Django form fields the existing classes, ids and placeholders. Do not use
  {{ form.as_p }}, because it changes the design.
- If something new must be shown, such as an error message or an empty list,
  reuse the existing styles and tell the user first.
- If a feature cannot work without a design change, STOP and ask the user.
- original_frontend/ is an untouched copy of the original frontend. Never edit it.
- After each step, compare the changed pages with original_frontend/ at desktop,
  tablet and mobile widths, and tell the user about any visual difference.

## How to work
- Do only the step the user asks for, then stop.
- Test each step. Then say which files changed, how the user can test it, and
  how the code works in simple words.

## Decisions so far
- Copy each page, CSS file and image into templates/ or static/ when its page is
  converted. Delete an original only when nothing uses it any more. The GitHub
  Pages demo needs the original files.
- Users log in with their email. At registration, save the email as the username
  too, so Django's normal login works without a custom manager.
- Dietitians who are waiting are not logged in; they see the application status
  page. Only an approved dietitian can log in.
- Users who have not finished the profile setup continue it after login.
- Form inputs are written by hand in the templates (to keep the design), and the
  Django forms in tracker/forms.py check the data.
- Errors use the existing application-message class.
- When a link in the design becomes a submit button, add the inline style already
  used in login.html, so it looks the same as the link did.
- The user asked to remove all "sample", "demo" and "preview" notes. Remove them
  from each page when it is converted. Do not show made-up numbers as real data:
  show 0 or "—" until the real data exists.
- Meals: Food, Meal and MealItem tables. The totals and targets are calculated in
  tracker/nutrition.py. The meal logger JavaScript is in static/js/meals.js.
- Each meal row has small "Edit" and "Delete" links (small-link class).
- TIME_ZONE is Asia/Dhaka, so use timezone.localdate() for "today".
- Habits: WaterEntry, SleepEntry and WeightEntry tables. The calculations are in
  tracker/habits.py. /habits/?date=2026-12-25 shows one day.
- Sleep and weight have one entry per user and date; saving again replaces it.
- The newest weight is copied to the profile, because the calorie target uses it.
- On the user pages, form errors use Django messages in a calorie-warning box.
- Clients: Profile.dietitian is the assigned dietitian. The admin sets it with the
  "Assigned Dietitian" dropdown on the admin page. Only approved dietitians count.
- CalorieLimit has one row per client and date. On a date with a limit, the limit
  replaces the calculated calorie target everywhere (see tracker/nutrition.py).
- The client calculations are in tracker/clients.py. A client of another dietitian
  gives a 404 page.
- Every client has the same neutral picture (client.svg), because there are no photo
  uploads. Clients without a published meal plan are "Pending Plan".
- Recipes and meal plans: Recipe, MealPlan (client + start date) and MealPlanItem
  (day 1-7, meal, recipe). The plan functions are in tracker/meal_plans.py.
- "Save Draft" hides a plan from the client. "Review & Assign" publishes it and needs
  at least one recipe on each of the 7 days.
- The recipe form has no inputs for macros or cooking time, so these can be empty and
  the pages show "—". Uploading PDF guides is not connected yet.
- Recipe photos use FileField, because ImageField needs the extra library Pillow. They
  are saved in media/, which is not in git.
- Admin page: "Remove" makes a user inactive (is_active), and "Restore" undoes it. The
  meals and habits are kept. Dietitians do not see inactive clients.
- "+ Add User" makes a temporary password, shown once in a message. Messages are kept
  in the session, not in a cookie.
- A food that is used in logged meals cannot be deleted.
- Reports are in tracker/reports.py. A regular user logged meals on at least half of
  the days of the week or month.
- Do not add a max attribute to number inputs that have no fixed width: the browser
  makes them narrower.
- Messages: the Message table and tracker/chat.py. A client writes only to the assigned
  dietitian. After a new assignment, the new dietitian does not see the old messages.
- static/js/messages.js asks /messages/<id>/new/?after=<last id> every 5 seconds with
  fetch(), but not while the tab is hidden. No WebSockets. Sending is a normal POST form.
- The answer contains HTML made from the same templates/tracker/includes/ files as the
  page, so the design is in one place and the message text is escaped.
- The dietitian's "Review" pop-ups have an added "Send" button. A recommendation is a
  message with a category. Files cannot be attached yet.
- SECRET_KEY is in .env (not in git). settings.py reads the file with plain Python.
  On a new computer, copy .env.example to .env and put a new key in it.
- My dietitian page: only the admin assigns dietitians. "Message" and "Select dietitian"
  in the directory explain this with an alert(). Dietitians have no photos, so client.svg
  is used. Languages and appointments have no data yet ("—" and "Not scheduled").
- Profile page: each section is its own form and view. A new email also becomes the
  username. A new weight is also saved as today's WeightEntry. The dietitian sees
  the dietary notes under "Dietary Restrictions".
- Reminder choices are saved, but no reminders are sent yet. Only metric units and the
  Asia/Dhaka time zone work. Profile photos cannot be saved yet.
- Change password: /change-password/ uses Django's PasswordChangeForm for all roles.
  Users have the form on their profile page. Dietitians open the page with the name badge
  on their dashboard, and admins with the "Admin" box.
- Forgot password uses Django's built-in class-based views (the user allowed this
  exception). They are set up in tracker/urls.py. The reset email is printed in the
  terminal (EMAIL_BACKEND in settings.py). All password pages share base_password.html.
- Notifications: the Notification table and tracker/notifications.py. The views call
  add_notification() for a message to a user and for a published meal plan, and
  check_calorie_limit() after saving a meal or a limit (once per day). No signals.
- The popover gets its data from a context processor (see settings.py). Opening it calls
  /notifications/read/ from static/js/notifications.js. Dietitians have no popover.
- Search: the boxes at the top open /search/?q=word (tracker/search.py), one page for all
  headings. Only on "My dietitian" does the box search the directory of that page.
- "Pages" in the search is a fixed list (PAGES in search.py). Change it when an article
  or a profile section changes.
- Favorites: FavoriteFood (user, food). "Save" / "Saved" in the meal logger uses fetch().
- Water entries have a "Delete" link that asks first.
- Only a waiting dietitian who registered or logged in from the same browser can save the
  "Apply for dietitian access" form (applicant_id in the session). The application status
  page sends visitors and rejected dietitians to the login page.
- The start date of a saved plan cannot be changed. For another week, choose the date on
  the plan builder before changing anything else, or open it with ?start=2026-12-25.
- The weight from profile step 1 is also today's WeightEntry.

## Commands (Windows PowerShell)
- Start the site: `venv\Scripts\python manage.py runserver`
- Run the tests: `venv\Scripts\python manage.py test --parallel 5`
- After changing models: `venv\Scripts\python manage.py makemigrations`, then
  `venv\Scripts\python manage.py migrate`
