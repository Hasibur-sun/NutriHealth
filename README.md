<div align="center">
  <img src="assets/images/hero-salad.jpg" alt="A fresh bowl of greens and vegetables" width="760">

  <h1>🥗 NutriHealth</h1>
  <p><strong>Find your balance.</strong></p>
  <p>A nutrition and healthy-habit tracking website designed to make everyday wellness feel clear, supportive, and personal.</p>

  <p>
    <a href="https://hasibur-sun.github.io/NutriHealth/">
      <img src="https://img.shields.io/badge/DESIGN_DEMO-OPEN_NUTRIHEALTH-0d7a5f?style=for-the-badge" alt="Open the NutriHealth design demo">
    </a>
  </p>

  <p>
    <a href="https://github.com/Hasibur-sun/NutriHealth">Source code</a>
    ·
    <a href="#set-up-the-project">Set up the project</a>
  </p>
</div>

---

## What is NutriHealth?

NutriHealth is a nutrition and wellness website for a university Web Programming project. Users track their meals and habits, dietitians guide their clients, and an admin manages the accounts and the food database.

The website is built with Django and saves its data in a SQLite database.

> The [design demo](https://hasibur-sun.github.io/NutriHealth/) on GitHub Pages shows only the original HTML and CSS pages with sample data. Accounts, saving and messages work only in the Django version, which you run on your own computer.

## What each role can do

| Role | Features |
| --- | --- |
| **User** | Set up a profile, log meals, save favorite foods, track water, sleep and weight, see calorie trends and download a CSV report, view meal plans and recipes, message the assigned dietitian, get notifications, and search. |
| **Dietitian** | See the assigned clients, set a daily calorie limit, make 7-day meal plans, add recipes, and send messages and recommendations. |
| **Admin** | Add, remove and restore users, assign dietitians, approve or reject dietitians, manage foods, and see reports. |

Each user sees only their own data, and each dietitian sees only their own clients.

## Set up the project

You need [Python](https://www.python.org/downloads/) 3.10 or newer and [Git](https://git-scm.com/downloads). The commands are for Windows PowerShell.

**1. Download the project**

```powershell
git clone https://github.com/Hasibur-sun/NutriHealth.git
cd NutriHealth
```

**2. Create a virtual environment and install Django**

```powershell
python -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
```

**3. Create the `.env` file with your own secret key**

```powershell
Copy-Item .env.example .env
venv\Scripts\python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
notepad .env
```

The second command prints a new key. In Notepad, replace `put-your-own-secret-key-here` with that key and save the file. The site does not start without `.env`.

**4. Create the database**

```powershell
venv\Scripts\python manage.py migrate
```

This also adds 10 foods and 9 recipes. There are no accounts yet.

**5. Create the admin account**

```powershell
venv\Scripts\python manage.py createsuperuser
```

| Question | What to type |
| --- | --- |
| Username | Your email in small letters, for example `admin@example.com` |
| Email | The same email again |
| Role | `admin` |
| Password | A password of at least 8 characters. It stays invisible while you type. |

The username and the email must be the same, because people log in with their email.

**6. Start the website**

```powershell
venv\Scripts\python manage.py runserver
```

Open <http://127.0.0.1:8000/> and log in. Press `Ctrl + C` in the terminal to stop the website.

## Try it

Use a private window or a second browser to be logged in with two accounts at the same time.

1. Create a **User** account on the register page and finish the 3 profile steps.
2. Create a **Dietitian** account. It has to wait for approval.
3. Log in as the admin, approve the dietitian, and assign the dietitian to the user.
4. Log in as the dietitian, set a calorie limit, publish a meal plan, and send a message.
5. Log in as the user to see the limit, the plan, the message and the notifications.

**Forgot password:** no real email is sent. The reset email, with its link, appears in the terminal where `runserver` is running.

## Run the tests

```powershell
venv\Scripts\python manage.py test
```

## Project map

```text
.
├── manage.py            # Runs the Django commands
├── nutrihealth/         # Settings and main addresses
├── tracker/             # The Django app
│   ├── models.py        # Database tables
│   ├── forms.py         # Checks the data that people send
│   ├── views.py         # One function for each page or action
│   ├── urls.py          # Addresses of the pages
│   ├── tests.py         # Automatic tests
│   └── ...              # Calculations for meals, habits, plans, search and reports
├── templates/           # HTML pages
├── static/              # CSS, JavaScript and images
├── original_frontend/   # Untouched copy of the original design
└── *.html, *.css, assets/, Dietitian/   # Files of the GitHub Pages demo
```

## What is not finished

- Reset emails appear in the terminal. They are not sent to a real mailbox.
- Reminder choices are saved, but no reminders are sent.
- Profile photos, message attachments and new PDF guides cannot be uploaded.
- Appointments, deep sleep, sleep efficiency and movement have no data yet.
- Only metric units and the Asia/Dhaka time zone work.
- Meals are logged for the current time. A date in the past cannot be chosen.
- Users cannot choose a dietitian. Only the admin assigns one.
- Recipes and calorie limits cannot be deleted, and foods and recipes cannot be edited.
- The approval of a dietitian cannot be taken back.
- The "Contact", "Terms" and "Privacy Policy" links have no pages yet.
- The settings are for a local computer (`DEBUG = True`), not for a public server.

## Built with

`HTML` · `CSS` · `JavaScript` · `Python` · `Django 5.2` · `SQLite`

---

<div align="center">
  <strong>NutriHealth — small, thoughtful steps toward feeling your best.</strong>
</div>
