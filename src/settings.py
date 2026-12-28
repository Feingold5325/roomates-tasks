"""
settings.py - קריאת הגדרות סודיות (מפתח AI, כתובת הגיליון המשותף וקוד הגישה אליו).

ההגדרות האלה אף פעם לא כתובות בקוד, כי המאגר ציבורי. סדר החיפוש:
  1. משתנה סביבה (בענן: app.py מעביר לשם את מה ששמור ב-Secrets)
  2. קובץ .env שבתיקיית הפרויקט (במחשב מקומי)
"""

import os

import config


def read_secret(name: str) -> str:
    """
    מקבל: שם ההגדרה, למשל GEMINI_API_KEY.
    מחזיר: הערך שלה, או "" אם היא לא הוגדרה.
    """
    value = os.environ.get(name, "").strip()
    if not value and config.ENV_FILE.exists():
        for line in config.ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            key, sep, text = line.partition("=")
            if sep and key.strip() == name:
                value = text.strip().strip('"').strip("'")
    return value
