"""Configure the optional Gmail transport for a local Ventory installation."""
import getpass
import os
from pathlib import Path
import re
import shutil
import tempfile

from dotenv import set_key


def main():
    backend = Path(__file__).resolve().parents[1] / "backend"
    email = input("Gmail or Google Workspace address: ").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise SystemExit("Enter a complete email address.")
    password = getpass.getpass("16-letter Google App Password (hidden): ").replace(" ", "")
    if not re.fullmatch(r"[a-zA-Z]{16}", password):
        raise SystemExit("Expected a 16-letter Google App Password.")
    save_config(backend, {"MANAGER_EMAIL": email, "EMAIL_MODE": "smtp", "SMTP_HOST": "smtp.gmail.com",
                          "SMTP_PORT": "587", "SMTP_USER": email, "SMTP_PASSWORD": password,
                          "SMTP_FROM": email, "SMTP_USE_TLS": "true", "SMTP_USE_SSL": "false"})


def save_config(backend, settings):
    config = backend / ".env"
    with tempfile.NamedTemporaryFile(dir=backend, delete=False) as handle:
        draft = Path(handle.name)
    try:
        shutil.copyfile(config if config.exists() else backend / ".env.example", draft)
        for key, value in settings.items():
            set_key(str(draft), key, value)
        os.replace(draft, config)
    finally:
        draft.unlink(missing_ok=True)
    print("Restart Ventory, then use Test email in Manager Alerts.")


if __name__ == "__main__":
    main()
