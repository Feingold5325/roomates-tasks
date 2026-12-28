"""
shared_sheet.py - התקשורת עם הגיליון המשותף של המערכת (חלק ב).

הקובץ היחיד שמדבר עם הגיליון. הוא לא יודע מה זו משימה או תורנות - רק
"קרא לשונית" ו"הוסף או עדכן שורות". מה קוראים ומה כותבים מחליט sync.py.

הפנייה היא לכתובת של סקריפט שמחובר לגיליון, ולכן לא צריך כאן מפתח של Google.
שתי הפעולות שהסקריפט צריך לתמוך בהן (תמיד POST עם גוף JSON):

  קריאה:         {"code": ..., "action": "read", "tab": "דיירים"}
  תשובה:         {"ok": true, "rows": [{"עמודה": "ערך", ...}, ...]}

  הוספה/עדכון:   {"code": ..., "action": "upsert", "tab": "משימות",
                  "key": "request_id", "rows": [{...}, ...]}
  תשובה:         {"ok": true}
  שורה שה-key שלה כבר קיים בלשונית מתעדכנת, ורק בעמודות שנשלחו. אחרת היא נוספת.

  שגיאה:         {"ok": false, "error": "הסבר"}

הקוד הסודי נשלח בגוף הבקשה ולא בכתובת, כדי שלא יישמר ביומנים של שרתים בדרך.
"""

import json
import time
import urllib.error
import urllib.request

import config
from src import settings


class SheetError(Exception):
    """הגיליון לא ענה, או ענה משהו שאי אפשר להשתמש בו. הטקסט מוצג למשתמש."""


def is_configured() -> bool:
    """האם הוגדרו כתובת וקוד. אם לא - המערכת עובדת כמו בחלק א, עם קבצים בלבד."""
    return bool(settings.read_secret(config.SHEET_URL_ENV_VAR)
                and settings.read_secret(config.SHEET_CODE_ENV_VAR))


def read_tab(tab: str) -> list[dict]:
    """
    מקבל: שם לשונית.
    מחזיר: השורות שלה, כל שורה כמילון {עמודה: ערך}. כל הערכים הם טקסט.
    """
    rows = _call({"action": "read", "tab": tab}).get("rows")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise SheetError(f"הלשונית '{tab}' חזרה במבנה לא צפוי")
    return [{str(k): "" if v is None else str(v).strip() for k, v in r.items()} for r in rows]


def upsert(tab: str, key: str, rows: list[dict]) -> None:
    """
    מקבל: שם לשונית, שם עמודת המזהה, ושורות.
    עושה: מוסיף שורות חדשות ומעדכן שורות קיימות לפי המזהה.
          שליחה חוזרת של אותן שורות לא יוצרת כפילויות.
    """
    if rows:
        _call({"action": "upsert", "tab": tab, "key": key,
               "rows": [{k: _plain(v) for k, v in r.items()} for r in rows]})


def _plain(value) -> str:
    """
    ערך כטקסט רגיל. מורידים =, + ו-@ מתחילת הטקסט: האתר פתוח לכולם,
    וגיליון עלול להריץ כנוסחה טקסט שמתחיל כך.
    """
    return str(value if value is not None else "").lstrip("=+@ ")


def _call(payload: dict) -> dict:
    """שולח בקשה אחת. מנסה שוב אם יש תקלת רשת (בטוח, כי שום פעולה לא מכפילה שורות)."""
    url = settings.read_secret(config.SHEET_URL_ENV_VAR)
    body = json.dumps({"code": settings.read_secret(config.SHEET_CODE_ENV_VAR), **payload},
                      ensure_ascii=False).encode("utf-8")
    problem = ""
    for attempt in range(1, config.SHEET_MAX_ATTEMPTS + 1):
        try:
            req = urllib.request.Request(
                url, data=body, method="POST",
                headers={"Content-Type": "application/json; charset=utf-8"})
            with urllib.request.urlopen(req, timeout=config.SHEET_TIMEOUT_SECONDS) as resp:
                answer = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            problem = f"הגיליון החזיר שגיאה {e.code}"
        except (OSError, ValueError) as e:
            # OSError = אין רשת או עבר הזמן. ValueError = חזר דף ולא נתונים, או כתובת לא תקינה.
            # הטקסט של השגיאה לא מוצג, כי הוא עלול לכלול את הכתובת הסודית.
            problem = ("הגיליון החזיר תשובה שאינה נתונים" if isinstance(e, ValueError)
                       else "אין תשובה מהגיליון")
        else:
            if isinstance(answer, dict) and answer.get("ok") is True:
                return answer
            detail = str(answer.get("error", "")) if isinstance(answer, dict) else ""
            raise SheetError(f"הגיליון דחה את הבקשה: {detail[:150] or 'בלי הסבר'}")
        if attempt < config.SHEET_MAX_ATTEMPTS:
            time.sleep(config.SHEET_RETRY_WAIT_SECONDS)
    raise SheetError(problem)
