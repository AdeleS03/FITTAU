# Welcome to FITTAU 🧘

**נושמים, נמתחים, מתחזקים**

FITTAU is a website for running a yoga studio. Trainees join, buy a membership and book workouts,
and managers run the whole studio from one place. The site is in Hebrew and works on computers and phones.

**[Visit the live site](https://fittau-studio.azurewebsites.net)** · [Try a demo account](#demo-accounts) · [Run it on your computer](#running-locally)

![The FITTAU home page](docs/screenshots/home.webp)

## What is it for?

A studio has a lot to keep track of: who has a valid membership, which workouts still have room, which coach
teaches what, and how much came in this month. FITTAU keeps all of it together and checks the studio's
rules by itself, so a workout is never overbooked and a coach is never assigned to a workout type they aren't certified for.

The studio offers 22 regular and 4 special workouts every week, 60 minutes each.

## For trainees

1. **Register** on the site. The health declaration can be signed now or later.
2. **Wait for approval** by a studio manager. The site shows a message until then.
3. **Buy a membership**, monthly or yearly.
4. **Book workouts** for the next 14 days, and cancel any time before they start.

A membership includes up to 3 regular workouts a week and 2 special workouts a month. Another special workout
costs extra, and the site shows the price and asks before booking it.

**The schedule:** choose a day, and see the coach, the difficulty of special workouts and the free places.

![The trainee's schedule, with a calendar and the workouts of the chosen day](docs/screenshots/schedule.webp)

| My membership | Buying a membership |
|---|---|
| ![Membership status, days left and purchase history](docs/screenshots/membership.webp) | ![The monthly and yearly plans with their prices](docs/screenshots/purchase.webp) |

**On a phone:**

<p>
  <img src="docs/screenshots/phone_schedule.webp" width="300" alt="The schedule on a narrow screen">
  <img src="docs/screenshots/phone_my.webp" width="300" alt="The trainee's booked workouts on a narrow screen">
</p>

## For managers

- **Approve** new trainees and see every member's details and purchases.
- **Schedule workouts** on a month calendar, and replace a coach when needed.
- **Manage coaches** and their certifications.
- **Create special workout types**, with a difficulty, number of places and price.
- **Update** membership prices.
- **View reports** on income, popular hours, bookings, cancellations and coaches.

**The month calendar:** what is planned on each day, and which hours are still free.

![The manager's month calendar with the workouts of the chosen day](docs/screenshots/calendar.webp)

**The reports:** charts, with the full table under each one.

![Income by month and the most popular hours of the week](docs/screenshots/reports.webp)

The people and numbers in the pictures are made-up demo data. The site doesn't charge real money: payments are only recorded.

## Demo accounts

These accounts come from `seed_v2.sql`. The password of every seeded account is `Fittau2027!`

| Role | Email |
|---|---|
| Manager | manager1@example.com, manager2@example.com |
| Trainees | trainee01@example.com … trainee60@example.com |

To add another manager: `python create_manager.py`.

## About the project

This is Part B of a university course project: a Flask web application, built on the database designed in Part A.

**Made by group 49:** Yuval Friedlander, Valeriya Kazhdan and Adele Stoller.

**Built with:** Python, Flask, Jinja, MySQL, HTML and CSS, and hosted on Azure.

## Running locally

1. Open the folder in PyCharm and choose the `InformationSystem` interpreter.
2. In the terminal:
   ```
   conda activate InformationSystem
   pip install -r requirements.txt
   ```
3. In MySQL Workbench run `schema.sql` and then `seed_v2.sql` (File > Open SQL Script, then the lightning icon).
4. Copy `.env.example` to `.env` and put your MySQL password in `DB_PASSWORD`.
5. `python main.py` and open http://127.0.0.1:5000

## Project structure

| File | Role |
|---|---|
| `main.py` | Routes: reads forms, checks the role on every route (GET and POST), renders pages |
| `db.py` | The only place with SQL: connection, `query`, `query_one`, `execute`, `transaction`, one function per query |
| `config.py` | Reads the settings from `.env` locally, or from environment variables in Azure. Holds no secrets |
| `.env.example` | Template for `.env`, the local file with the DB password. `.env` is in `.gitignore` and never uploaded |
| `create_manager.py` | Creates a manager from the terminal (managers do not register through the site) |
| `schema.sql` | Creates the `fittau` database and its 10 tables (Part A, section 4) |
| `seed_v2.sql` | Starting data: 2 managers, 6 coaches, 60 trainees, 7 special types, 26 fixed slots, workouts 22.11.2026–30.01.2027, registrations, cancellations and payments |
| `sql_reports/` | The five SQL reports from Part A |
| `templates/` | Jinja pages; all extend `layout.html` |
| `static/` | `styles.css`, the logo files, icons, fonts and pictures |
| `docs/screenshots/` | The pictures in this README |
| `.github/workflows/deploy.yml` | Updates the live site after every push to `main` |

## Business rules and where they are enforced

All the rules run on the server, in `db.py`, inside one transaction with the INSERT/UPDATE they protect.

* **Valid membership** = approved + health declaration signed + a paid period covering today (`has_valid_membership`).
* **Purchase** starts today, or the day after the last purchased period ends. The price comes from `MembershipPlans`, never from the form.
* **Booking** (`book_workout`): valid membership; a paid period covers the workout date (a renewal bought in advance counts); the workout has not started and starts within 14 days; no earlier row for the same workout (even a cancelled one); a free place (20, or the type's capacity); fewer than 3 active regular registrations in the Sunday–Saturday week; for special workouts, fewer than 2 free active registrations in the workout's month, otherwise the price is shown and must be confirmed. The trainee and workout rows are locked with `SELECT … FOR UPDATE`, so two bookings at the same moment cannot pass a quota or take the same last place.
* **Cancel** is an UPDATE of `CancelledAt`, only before the workout starts and while the membership is valid. Paid amounts are not refunded.
* **Coaches** are removed with an UPDATE of `RemovedAt`. A certification cannot be removed while the coach has a future workout of that type.
* **Scheduling**: the date's weekday must match the slot, the date must be in the future, the coach must be active (and certified for special workouts). Editing saves the manager who made the change; the special type changes only while there are no active registrations.
* **Capacity** of a special type can shrink only if no future workout of the type has more active registrations than the new capacity.

## Deployment (Azure App Service + Azure Database for MySQL)

Every push to `main` updates the live site automatically (`.github/workflows/deploy.yml`; progress is in the
repository's Actions tab). Database changes are not deployed: run SQL on the Azure server separately.

Environment variables on the App Service: `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME=fittau`,
`SECRET_KEY` (a long random string), `TZ=Asia/Jerusalem`, `SCM_DO_BUILD_DURING_DEPLOYMENT=1`.
Startup command:

```
gunicorn --bind=0.0.0.0 --timeout 600 main:app
```

There is no `.env` file in the cloud; `config.py` reads the same names from the App Service settings.
In the cloud the app runs `SET time_zone = '+02:00'` on each connection so that `NOW()` and
`CURDATE()` follow Israel time (change to `+03:00` in summer time).
