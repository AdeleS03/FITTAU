# Copy this file to config.py and fill in your local MySQL password.
# config.py is listed in .gitignore, so your password never reaches GitHub.
# In Azure the same values come from environment variables (see main.py).

DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "YOUR_MYSQL_PASSWORD",
    "database": "fittau",
}

# Any long random string. Flask uses it to sign the session cookie.
SECRET_KEY = "change-this-to-a-long-random-string"
