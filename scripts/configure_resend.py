"""Configure HTTPS delivery locally. No recipient mailbox credentials are needed."""
import getpass
import re
from pathlib import Path

from configure_gmail import save_config


def main():
    print("Use a sending key from https://resend.com/api-keys. Alert content goes to Resend.")
    email = input("Recipient (use your Resend account address for the test sender): ").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise SystemExit("Enter a complete email address.")
    key = getpass.getpass("Resend API key (hidden): ").strip()
    if not re.fullmatch(r"re_[A-Za-z0-9_-]+", key):
        raise SystemExit("Expected a Resend key starting with re_.")
    save_config(Path(__file__).resolve().parents[1] / "backend",
                {"MANAGER_EMAIL": email, "EMAIL_MODE": "resend", "RESEND_API_KEY": key})
    print("Use Save recipient in Manager Alerts to replace any previous dashboard override.")


if __name__ == "__main__":
    main()
