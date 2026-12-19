<div align="center">
  <img src="assets/images/hero-salad.jpg" alt="A fresh bowl of greens and vegetables" width="760">

  <h1>🥗 NutriHealth</h1>
  <p><strong>Find your balance.</strong></p>
  <p>A nutrition and healthy-habit tracking website designed to make everyday wellness feel clear, supportive, and personal.</p>

  <p>
    <a href="https://hasibur-sun.github.io/NutriHealth/">
      <img src="https://img.shields.io/badge/LIVE_DEMO-OPEN_NUTRIHEALTH-0d7a5f?style=for-the-badge" alt="Open the NutriHealth live demo">
    </a>
  </p>

  <p>
    <a href="https://github.com/Hasibur-sun/NutriHealth">Source code</a>
    ·
    <a href="https://hasibur-sun.github.io/NutriHealth/login.html">Go to sign in</a>
  </p>
</div>

---

## What is NutriHealth?

NutriHealth is a responsive frontend prototype for a nutrition and wellness platform. It brings meal tracking, daily habits, dietitian guidance, and administrative tools together in one approachable experience.

The project is built with HTML, CSS, and lightweight JavaScript. It is currently a **frontend-only demo**: the screens use sample information and are not connected to a server or database.

## Explore the website

| Area | What you can explore |
| --- | --- |
| **Welcome & account setup** | Discover the project, choose User, Dietitian, or Admin at sign in, and preview profile setup and password reset screens. |
| **User workspace** | Review a daily nutrition overview, sample meals, hydration and habit summaries, meal plans, recipes, and nutrition guides. |
| **Calorie trends** | Switch between weekly and monthly sample trends, download a CSV report, and preview the alert shown when the daily calorie target is exceeded. |
| **Dietitian workspace** | Browse clients, review sample client profiles and meal logs, prepare meal plans, explore resources, and view the messaging interface. |
| **Client calorie limits** | In a client's Meal Logs tab, record a calorie limit for a selected date. The demo saves it locally in that browser; it is not sent to the client. |
| **Admin workspace** | Preview user management, dietitian approval, food database, and report sections. |

### Quick links

- [Open the live website](https://hasibur-sun.github.io/NutriHealth/)
- [Sign in and choose a workspace](https://hasibur-sun.github.io/NutriHealth/login.html)
- [User overview](https://hasibur-sun.github.io/NutriHealth/overview.html)
- [Dietitian dashboard](https://hasibur-sun.github.io/NutriHealth/Dietitian/index.html)
- [Admin panel](https://hasibur-sun.github.io/NutriHealth/admin.html)
- [View the source repository](https://github.com/Hasibur-sun/NutriHealth)

## How to try it

1. Open the [live website](https://hasibur-sun.github.io/NutriHealth/).
2. Select **Get started** or open the [sign-in page](https://hasibur-sun.github.io/NutriHealth/login.html).
3. Choose **User**, **Dietitian**, or **Admin** to preview that workspace.

No account or password is connected to a real authentication service in this prototype.

To explore locally, clone or download this repository and open `index.html` in a browser. The project does not currently require a package install or build step.

## Project map

```text
.
├── index.html              # Welcome page
├── login.html              # Shared role selection and sign-in preview
├── overview.html           # User dashboard and calorie trends
├── meals.html              # Meal tracking interface
├── habits.html             # Daily habit tracking
├── meal-plans.html         # User meal plans
├── dietitian.html          # Dietitian discovery
├── messages.html           # User messaging interface
├── recipes-guides.html     # Recipes and nutrition guidance
├── user-profile.html       # User profile and preferences
├── admin.html              # Admin workspace
├── Dietitian/              # Dietitian dashboard and client tools
└── assets/images/          # Project photography and illustrations
```

## Important demo limitations

- Meals, nutrition totals, trends, reports, and dashboard figures are sample data.
- Calorie reports are generated from sample values as downloadable CSV files.
- The calorie warning responds to the displayed sample intake and target.
- Dietitian calorie limits are stored in the current browser only. They are not shared with a client or another device.
- Sign-in, applications, messaging, user management, approvals, and food database actions are visual previews; there is no backend, database, or real account system yet.

These features can be connected to persistent data and real services as the project moves into backend development.

## Built with

`HTML` · `CSS` · `JavaScript` · `GitHub Pages`

---

<div align="center">
  <strong>NutriHealth — small, thoughtful steps toward feeling your best.</strong>
</div>
