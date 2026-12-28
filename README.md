# FITTAU – yoga studio management system (Part B)

A Flask web application for the FITTAU studio, built on the database designed in Part A.
Trainees register, wait for approval, buy a membership, sign a health declaration, and book or
cancel workouts. Managers approve trainees, manage coaches, certifications, special workout types,
prices and the schedule, and view reports.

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
| `static/` | `styles.css` (logo colors) and `logo.svg` |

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

## Demo accounts (from seed_v2.sql)

The password of every seeded account is `Fittau2027!`

| Role | Email |
|---|---|
| Manager | manager1@example.com, manager2@example.com |
| Trainees | trainee01@example.com … trainee60@example.com |

To add another manager: `python create_manager.py`.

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

Live site: https://fittau-studio.azurewebsites.net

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
