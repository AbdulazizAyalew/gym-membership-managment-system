"""Copy the shared presentation template into each independently built image.

Run after editing ui/base.html. Business components share no models or database.
"""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parent.parent
for service in ("accounts", "registration", "approval", "payments"):
    destination = root / "services" / service / "templates" / "base.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / "ui" / "base.html", destination)
