"""
config.py - הגדרות קבועות של המערכת (ללא לוגיקה).

קובץ זה לא "עושה" כלום בעצמו: הוא מרכז במקום אחד את כל
הנתיבים, הערכים החוקיים והכללים העסקיים, כך שכל שאר הקבצים
קוראים מכאן. שינוי כלל = שינוי שורה אחת כאן, ולא חיפוש בקוד.
"""

from pathlib import Path

# ---------------------------------------------------------------
# 1. נתיבים (Paths)
# ---------------------------------------------------------------
# BASE_DIR = התיקייה שבה נמצא הקובץ הזה, כלומר תיקיית הפרויקט.
# כך המערכת תעבוד בכל מחשב, בלי תלות במיקום שבו הועתקה.
BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"          # קלט
OUTPUT_DIR = BASE_DIR / "output"      # פלט בפורמט קבוע
LOGS_DIR = BASE_DIR / "logs"          # לוג טקסט מפורט לכל הרצה
PROMPTS_DIR = BASE_DIR / "prompts"    # פרומפט המערכת (נספח ג)

# קובצי קלט
ROOMMATES_FILE = DATA_DIR / "roommates.csv"
WEEKLY_CHORES_FILE = DATA_DIR / "weekly_chores.csv"
REQUESTS_INBOX_FILE = DATA_DIR / "requests_inbox.csv"

# קובצי פלט
WEEKLY_SCHEDULE_FILE = OUTPUT_DIR / "weekly_schedule.csv"
TASK_LOG_FILE = OUTPUT_DIR / "task_log.csv"
LANDLORD_MESSAGES_FILE = OUTPUT_DIR / "landlord_messages.csv"
SHEET_ROOMMATES_FILE = OUTPUT_DIR / "roommates_from_sheet.csv"   # הדיירים מהגיליון המשותף
SCORES_FILE = OUTPUT_DIR / "scores.csv"
RUN_LOG_FILE = OUTPUT_DIR / "run_log.csv"
WEEKLY_MESSAGE_FILE = OUTPUT_DIR / "weekly_message.txt"   # הודעת התורנות לוואטסאפ

# קידוד הקבצים: utf-8-sig ולא utf-8 רגיל.
# הסיבה: Excel פותח עברית כג'יבריש אם אין בתחילת הקובץ "סימן BOM".
# utf-8-sig מוסיף את הסימן הזה, ולכן הקבצים ייפתחו תקין גם ב-Excel.
CSV_ENCODING = "utf-8-sig"

# ---------------------------------------------------------------
# 2. ערכים חוקיים לפלט ה-AI (משמשים את בדיקת התקינות)
# ---------------------------------------------------------------
# הקודים באנגלית כדי שההשוואה בקוד תהיה חד-משמעית.
# התוויות בעברית משמשות רק לתצוגה בדוחות.
DOMAINS = {
    "plumbing": "אינסטלציה",
    "electrical": "חשמל",
    "furniture_assembly": "ריהוט והרכבה",
    "cleaning": "ניקיון",
    "other": "אחר",
}

RESPONSIBILITIES = {
    "landlord": "בעל הדירה",
    "roommates": "שותפים",
    "unclear": "לא ברור",      # נוסף בפרומפט v2 - פנייה בלי משימה ברורה
}
RESPONSIBILITY_UNCLEAR = "unclear"

# תאריך יעד למשימה ששובצה לשותף: כמה ימים מיום הגשת הפנייה, לפי הדחיפות.
# כלל עסקי קבוע בקוד - ה-AI רק מעריך דחיפות, הקוד קובע את התאריך.
DUE_DAYS_BY_URGENCY = {3: 1, 2: 3, 1: 7}

# טווח חוקי לדחיפות ולמאמץ (כולל שני הקצוות)
SCORE_MIN = 1
SCORE_MAX = 3

# אורך מקסימלי לטיוטה שה-AI מנסח (הגנה מפני פלט חריג)
MAX_DRAFT_LENGTH = 600
# אורך מקסימלי לשם של פריט לקנייה (שם קצר, לא משפט)
MAX_PURCHASE_LENGTH = 60

# ---------------------------------------------------------------
# 3. סטטוסים של פנייה ביומן המטלות
# ---------------------------------------------------------------
STATUS_ASSIGNED = "assigned_to_roommate"      # שובצה לשותף
STATUS_LANDLORD = "landlord_draft_saved"      # טיוטה לבעל הדירה נשמרה
STATUS_MANUAL = "needs_manual_review"         # דורש בדיקה ידנית (תשובת AI פסולה)
STATUS_UNCLEAR = "unclear_rewrite_requested"  # ה-AI לא הבין - המדווח התבקש לנסח מחדש
STATUS_CANCELLED = "cancelled"                # בוטלה ידנית אחרי בדיקה

STATUS_LABELS = {
    STATUS_ASSIGNED: "שובץ לשותף",
    STATUS_LANDLORD: "טיוטה לבעל הדירה",
    STATUS_MANUAL: "דורש בדיקה ידנית",
    STATUS_UNCLEAR: "לא ברורה - התבקש ניסוח מחדש",
    STATUS_CANCELLED: "בוטלה",
}

# ---------------------------------------------------------------
# 4. כללים עסקיים (דטרמיניסטיים) - הוחלטו בשלב התכנון
# ---------------------------------------------------------------
# האם מטלה שבועית קבועה מוסיפה ניקוד לשותף? כן - כדי שהחלוקה
# החודשית תהיה הוגנת ותתחשב בכל העבודה, לא רק בחד-פעמיות.
WEEKLY_CHORES_GIVE_POINTS = True

# כמה נקודות מקבל שותף על משימה: בדיוק ערך ה"מאמץ" שלה (1-3).
# (כלל קבוע בקוד - ה-AI רק מעריך מאמץ, הקוד מחליט כמה נקודות.)

# שבירת שוויון בניקוד, לפי הסדר:
#   1. מי ששובץ לאחרונה לפני הכי הרבה זמן (או מעולם לא שובץ)
#   2. לפי מזהה השותף (roommate_id) בסדר עולה
# הניקוד מתאפס בתחילת כל חודש קלנדרי (נשמרת היסטוריה לפי חודש).

# תאריך ההתחלה של הסבב (יום ראשון - שבוע ישראלי, ראשון עד שבת).
# שבוע 0 = השבוע שמתחיל בתאריך הזה. מספר השבוע מחושב תמיד ממנו,
# ולכן אותו תאריך נותן תמיד אותו שיבוץ.
ROTATION_START_DATE = "2026-11-22"

# ---------------------------------------------------------------
# 5. הגדרות מודל ה-AI
# ---------------------------------------------------------------
# המודל הראשי: Gemini 3.5 Flash Lite - יציב (Stable) וחינמי.
# מכסה חינמית (נבדק ב-24.11.2026 בעמוד Rate Limit ב-AI Studio):
#   3.5-flash-lite: 15 בקשות לדקה, 500 ביום
#   3.6-flash:       5 בקשות לדקה,  20 ביום  <- קטן מדי למערכת שרצה כל יום
# בהתחלה 3.6-flash היה הראשי, אבל ביום הפיתוח הראשון חרגנו מ-20 הבקשות היומיות,
# והגיבוי ענה על 17 מתוך 19 קריאות בהרצות המתועדות. לכן הוחלף הסדר.
# gemini-2.5-flash נפסל: הוא מסומן Deprecated, ומ-1.12.2026 בקשות אליו
# מנותבות למודל אחר - כלומר ההרצות היו משתנות בלי שנדע.
AI_MODEL_NAME = "gemini-3.5-flash-lite"
# מודל גיבוי - יציב וחינמי גם הוא. משמש רק אם הראשי עמוס / לא עונה.
AI_FALLBACK_MODEL_NAME = "gemini-3.6-flash"
AI_API_URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
              "{model}:generateContent")
AI_API_KEY_ENV_VAR = "GEMINI_API_KEY"   # שם המשתנה שמכיל את המפתח (בקובץ .env)
ENV_FILE = BASE_DIR / ".env"

# temperature = 0: המודל בוחר תמיד את התשובה הסבירה ביותר, וכך
# אותה פנייה מקבלת סיווג עקבי ככל האפשר בין הרצות.
AI_TEMPERATURE = 0
AI_TIMEOUT_SECONDS = 60
AI_MAX_ATTEMPTS = 2          # ניסיונות לכל מודל אם השרת עמוס / איטי / חרגנו מקצב
AI_RETRY_WAIT_SECONDS = 10   # המתנה לפני ניסיון חוזר

# סימון לפנייה שנכשלה בגלל תקלה טכנית בקריאה ל-AI (לא בגלל תשובה שגויה).
# פנייה כזו תישלח שוב אוטומטית בהרצה הבאה, במקום להיתקע בבדיקה ידנית.
AI_FAILURE_NOTE_PREFIX = "קריאת ה-AI נכשלה"
# שניות בין פנייה לפנייה, כדי לא לחרוג ממגבלת הקצב החינמית (15 בקשות לדקה):
# 4 שניות המתנה + כשנייה תשובה = כ-12 בקשות לדקה, עם מרווח ביטחון.
AI_PAUSE_BETWEEN_CALLS = 4

# גרסת הפרומפט הפעילה. גרסאות קודמות נשמרות בתיקייה (נספח ג).
PROMPT_VERSION = "v5"     # הקודמות נשמרו להשוואה; השינויים מתועדים ב-prompts/CHANGELOG.md
SYSTEM_PROMPT_FILE = PROMPTS_DIR / f"system_prompt_{PROMPT_VERSION}.txt"

# יומן התשובות הגולמיות של ה-AI (לבקרת איכות ולנספח ב)
AI_RAW_LOG_FILE = OUTPUT_DIR / "ai_raw_log.csv"

# ---------------------------------------------------------------
# 6. הגיליון המשותף (חלק ב) - ראו src/shared_sheet.py ו-src/sync.py
# ---------------------------------------------------------------
# הכתובת והקוד הסודי לא כתובים כאן, כי המאגר ציבורי: הם נקראים מ-.env,
# או מ-Secrets באתר. כשהם לא מוגדרים, המערכת עובדת עם קבצים בלבד.
SHEET_URL_ENV_VAR = "SHARED_SHEET_URL"
SHEET_CODE_ENV_VAR = "SHARED_SHEET_CODE"

# לשוניות שהמערכת קוראת
SHEET_TAB_TENANTS = "דיירים"
SHEET_TENANT_ID = "tenant_id"
SHEET_TENANT_NAME = "name"
SHEET_TAB_APARTMENT = "הדירה_שלנו"
SHEET_APARTMENT_ADDRESS = "כתובת"
SHEET_APARTMENT_PHONE = "טלפון בעל הדירה"
# לשוניות שהמערכת כותבת (רק היא כותבת אליהן)
SHEET_TAB_TASKS = "משימות"
SHEET_TAB_PURCHASES = "קניות"
SHEET_TAB_WEEKLY = "תורנות"

SHEET_WEEKS_AHEAD = 8          # לכמה שבועות קדימה נכתבת התורנות, כולל השבוע הנוכחי
SHEET_REFRESH_SECONDS = 60     # כל כמה זמן בודקים דיירים, או מנסים שוב כתיבה שנכשלה
SHEET_TIMEOUT_SECONDS = 30
SHEET_MAX_ATTEMPTS = 2
SHEET_RETRY_WAIT_SECONDS = 2
