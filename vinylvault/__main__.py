from pathlib import Path

from dotenv import dotenv_values

from . import db
from .app import main

if __name__ == "__main__":
    db.configure(dotenv_values(Path(__file__).resolve().parents[1] / ".env",
                               encoding="utf-8-sig", interpolate=False))
    main()
