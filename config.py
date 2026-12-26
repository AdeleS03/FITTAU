"""Settings for FITTAU, read from environment variables.

Locally the values come from a .env file next to this one (copy .env.example to .env and fill it in).
.env is in .gitignore, so the password never reaches GitHub. In Azure there is no .env file:
the same names are set as App Service environment variables, and those win over the file.
This file holds no secrets, so it is uploaded to GitHub.
"""
import os
from pathlib import Path


def load_env_file(path):
    """Reads KEY=VALUE lines into os.environ. Lines starting with # are comments.
    A variable that is already set (for example in Azure) is not overwritten."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]  # allow KEY="value with spaces"
        os.environ.setdefault(key.strip(), value)


load_env_file(Path(__file__).with_name(".env"))

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "fittau"),
}

# MySQL in Azure runs in UTC. There NOW() and CURDATE() must follow Israel time, or quotas
# and reports go wrong around midnight. WEBSITE_SITE_NAME exists only inside Azure App Service.
# +02:00 is Israel winter time; change it to +03:00 in summer time.
DB_TIME_ZONE = os.getenv("DB_TIME_ZONE") or ("+02:00" if os.getenv("WEBSITE_SITE_NAME") else None)

# Flask signs the session cookie with this. Without it, a random key is used and every
# restart logs all users out.
SECRET_KEY = os.getenv("SECRET_KEY") or os.urandom(32).hex()
