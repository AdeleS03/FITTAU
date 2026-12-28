"""Creates a manager account from the terminal. Managers do not register through the site.

Run:  python create_manager.py
"""
import re
from datetime import date
from getpass import getpass

from werkzeug.security import generate_password_hash

import db
from main import app


def ask(prompt, pattern=r".+"):
    """Asks until the answer matches the pattern."""
    while True:
        value = input(prompt).strip()
        if re.fullmatch(pattern, value):
            return value
        print("  ערך לא תקין, נסו שוב.")


def main():
    user_id = ask("תעודת זהות (9 ספרות): ", r"[0-9]{9}")
    full_name = ask("שם מלא: ")
    phone = ask("טלפון: ", r"[0-9+\- ]{7,20}")
    birth_date = date.fromisoformat(ask("תאריך לידה (YYYY-MM-DD): ", r"\d{4}-\d{2}-\d{2}"))
    email = ask("דוא״ל: ", r"[^@\s]+@[^@\s]+\.[^@\s]+").lower()
    password = getpass("סיסמה (לפחות 6 תווים): ")
    while len(password) < 6:
        password = getpass("קצרה מדי. סיסמה: ")

    with app.app_context():
        try:
            db.add_manager(user_id, full_name, phone, birth_date, email, generate_password_hash(password))
        except db.RuleError as error:
            print(error)
            return
    print("המנהל נוצר. אפשר להתחבר באתר עם הדוא״ל והסיסמה.")


if __name__ == "__main__":
    main()
