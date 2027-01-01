"""
sync.py - מה עובר בין המערכת לבין הגיליון המשותף (חלק ב). בלי AI.

קורא מהגיליון:  הדיירים, פרטי הדירה, והמשימות והתורנות שכבר נרשמו בו.
כותב לגיליון:   משימות, קניות, ותורנות לשבועות הקרובים.

למה קוראים בחזרה את מה שכתבנו: באתר בענן הקבצים נמחקים כשהשרת עולה מחדש.
בלי השחזור, המספור היה חוזר ל-Q001 ודורס בגיליון משימה קיימת, והניקוד
החודשי היה מתאפס. לכן יש כלל אחד: אין כתיבה לגיליון לפני שחזור שהצליח.

רק האתר (app.py) מפעיל את השחזור. לכן הרצות משורת הפקודה, הרצות מתועדות
ובדיקות אף פעם לא כותבות לגיליון.
"""

import re
import shutil
import threading
import time

import config
from src import assignment, clock, rotation, shared_sheet, storage

ROOMMATES_COLUMNS = ["roommate_id", "name", "active"]
INBOX_COLUMNS = ["request_id", "submitted_at", "reporter_id", "request_text"]
PURCHASE_COLUMNS = ["request_id", "item", "added_at",
                    "assigned_to_id", "assigned_to_name", "completed_at"]

_lock = threading.Lock()


class _State:
    ready = False             # האם השחזור הצליח מאז שהשרת עלה
    tenants_checked = 0.0     # מתי נבדקו הדיירים לאחרונה
    push_failed_at = 0.0      # מתי נכשלה הכתיבה האחרונה (0 = הכול נכתב)
    problem = ""              # הסבר למשתמש על התקלה האחרונה מול הגיליון
    apartment = {}            # פרטי הדירה, לתצוגה
    skipped_ids = set()       # מזהים של שורות פגומות בגיליון, כדי שלא ניתן אותם שוב


# ---------------------------------------------------------------
# מה שהאתר מפעיל בכל טעינת עמוד
# ---------------------------------------------------------------
def open_page() -> bool:
    """
    עושה: בטעינה הראשונה אחרי שהשרת עלה - משחזר את הנתונים מהגיליון.
          בטעינות הבאות - בודק מדי פעם אם הדיירים השתנו, ומנסה שוב
          לכתוב אם הכתיבה הקודמת נכשלה.
    מחזיר: True אם התורנות של השבוע צריכה חישוב מחדש (הדיירים השתנו, או
           שהיא עוד לא קיימת). החישוב עצמו נעשה ב-pipeline.
    זורק: SheetError אם השחזור נכשל. בלי שחזור אי אפשר לעבוד עם הגיליון.
    """
    with _lock:
        now = time.monotonic()
        if not _State.ready:
            recompute = _restore()
            extend = not recompute            # חישוב מחדש ממילא שולח את השבועות הבאים
            retry = False
        else:
            recompute = extend = False
            if now - _State.tenants_checked > config.SHEET_REFRESH_SECONDS:
                _State.tenants_checked = now
                try:
                    recompute = _load_tenants()
                except shared_sheet.SheetError as e:
                    _State.push_failed_at = now
                    _State.problem = str(e)   # ממשיכים עם הדיירים שכבר ידועים
            retry = (_State.push_failed_at
                     and now - _State.push_failed_at > config.SHEET_REFRESH_SECONDS)
            if retry:
                _State.push_failed_at, _State.problem = 0.0, ""
    if retry:
        push_tasks()
    if retry or extend:
        push_weeks()
    return recompute


def problem() -> str:
    """הסבר על תקלה פתוחה מול הגיליון, או "" אם הכול תקין."""
    parts = [_State.problem] if _State.problem else []
    if _State.skipped_ids:
        parts.append(f"{len(_State.skipped_ids)} משימות בגיליון לא נטענו, כי הפורמט שלהן "
                     f"השתנה: {', '.join(sorted(_State.skipped_ids))}")
    return ". ".join(parts)


def apartment() -> dict:
    """פרטי הדירה מהגיליון (כתובת, טלפון של בעל הדירה), או {} אם אין."""
    return _State.apartment


def known_ids() -> set:
    """כל מזהי הפניות שכבר תפוסים, גם אלה שאינם בתיבת הפניות של השרת."""
    return {r["request_id"] for r in storage.read_csv(config.TASK_LOG_FILE)} | _State.skipped_ids


# ---------------------------------------------------------------
# קריאה מהגיליון
# ---------------------------------------------------------------
def _load_tenants() -> bool:
    """
    קורא את לשונית הדיירים (מזהה ושם) ושומר אותם כקובץ השותפים.
    מחזיר True אם הרשימה השתנתה.
    """
    rows = [{"roommate_id": r.get(config.SHEET_TENANT_ID, ""),
             "name": r.get(config.SHEET_TENANT_NAME, ""), "active": "yes"}
            for r in shared_sheet.read_tab(config.SHEET_TAB_TENANTS)]
    rows = [r for r in rows if r["roommate_id"] and r["name"]]
    if not rows:
        raise shared_sheet.SheetError("עוד אין דיירים בגיליון. צריך קודם לבחור דירה")
    if len({r["roommate_id"] for r in rows}) != len(rows):
        raise shared_sheet.SheetError("בגיליון יש שני דיירים עם אותו מזהה")

    changed = rows != storage.read_csv(config.SHEET_ROOMMATES_FILE)
    storage.write_csv(config.SHEET_ROOMMATES_FILE, rows, ROOMMATES_COLUMNS)
    config.ROOMMATES_FILE = config.SHEET_ROOMMATES_FILE
    return changed


def _valid_task(row: dict) -> bool:
    """
    שורת משימה שאפשר להמשיך לעבוד איתה: סטטוס מוכר ותאריכים בפורמט שלנו.
    (מישהו עלול לערוך את הגיליון ביד, וגיליון עלול לשנות תאריכים מעצמו.)
    """
    if row.get("status") not in config.STATUS_LABELS:
        return False
    if not re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", row.get("submitted_at", "")):
        return False
    if row["status"] == config.STATUS_ASSIGNED:
        return bool(row.get("points_awarded", "").isdigit()
                    and re.fullmatch(r"\d{4}-\d{2}-\d{2}", row.get("due_date", "")))
    return True


def _valid_week(row: dict) -> bool:
    return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row.get("week_start", ""))
                and row.get("effort", "").isdigit())


def _restore() -> bool:
    """
    קורא מהגיליון את כל מה שהמערכת צריכה כדי להמשיך מאיפה שעצרה,
    ובונה ממנו את הקבצים המקומיים. קודם קוראים הכול ורק אז כותבים,
    כדי שתקלה באמצע לא תשאיר מצב חצי משוחזר.
    מחזיר True אם התורנות של השבוע שבגיליון לא מתאימה לדיירים של היום.
    """
    _State.problem = ""
    _load_tenants()
    task_rows = [r for r in shared_sheet.read_tab(config.SHEET_TAB_TASKS) if r.get("request_id")]
    week_rows = shared_sheet.read_tab(config.SHEET_TAB_WEEKLY)
    try:
        _State.apartment = next(iter(shared_sheet.read_tab(config.SHEET_TAB_APARTMENT)), {})
    except shared_sheet.SheetError:
        _State.apartment = {}          # רק לתצוגה, ולכן לא עוצרים בגללה

    tasks = [r for r in task_rows if _valid_task(r)]
    _State.skipped_ids = {r["request_id"] for r in task_rows if not _valid_task(r)}
    this_week = rotation.week_start_of(clock.today()).isoformat()
    weeks = [r for r in week_rows if _valid_week(r) and r["week_start"] <= this_week]

    # אם היו כאן נתונים מקומיים - שומרים עותק לפני שמחליפים אותם
    if storage.read_csv(config.TASK_LOG_FILE):
        shutil.copy(config.TASK_LOG_FILE,
                    config.TASK_LOG_FILE.with_name("task_log_before_sheet.csv"))

    def only(columns, rows):
        return [{c: r.get(c, "") for c in columns} for r in rows]

    storage.write_csv(config.TASK_LOG_FILE, only(assignment.TASK_LOG_COLUMNS, tasks),
                      assignment.TASK_LOG_COLUMNS)
    storage.write_csv(config.REQUESTS_INBOX_FILE, only(INBOX_COLUMNS, tasks), INBOX_COLUMNS)
    storage.write_csv(config.LANDLORD_MESSAGES_FILE,
                      [_landlord_row(r) for r in tasks if r["status"] == config.STATUS_LANDLORD],
                      assignment.LANDLORD_COLUMNS)
    storage.write_csv(config.WEEKLY_SCHEDULE_FILE, only(rotation.SCHEDULE_COLUMNS, weeks),
                      rotation.SCHEDULE_COLUMNS)
    assignment.write_scores_report(rotation.load_active_roommates(), weeks, tasks)
    _State.tenants_checked = time.monotonic()
    _State.ready = True

    def who(rows):
        return sorted((r["chore_id"], r["roommate_id"], r["roommate_name"]) for r in rows)
    return who(r for r in weeks if r["week_start"] == this_week) \
        != who(rotation.build_schedule(clock.today()))


def _landlord_row(task: dict) -> dict:
    """הודעה לבעל הדירה, כפי שהיא נגזרת משורת המשימה שלה."""
    return {"request_id": task["request_id"], "submitted_at": task["submitted_at"],
            "created_at": task.get("processed_at", ""), "domain": task.get("domain", ""),
            "urgency": task.get("urgency", ""), "message_draft": task.get("task_description", ""),
            "sent": task.get("landlord_sent") or "no"}


# ---------------------------------------------------------------
# כתיבה לגיליון
# ---------------------------------------------------------------
def split_items(text: str) -> list[str]:
    """
    'נייר אלומיניום, סבון ידיים' -> ['נייר אלומיניום', 'סבון ידיים'].
    פסיק בין שתי ספרות (1,5 ליטר) הוא חלק מהפריט ולא מפריד.
    """
    parts = (p.strip() for p in re.split(r"(?<!\d),|,(?!\d)", text or ""))
    return list(dict.fromkeys(p for p in parts if p))


def purchase_rows(task_rows: list[dict]) -> list[dict]:
    """
    מקבל: שורות יומן המטלות.
    מחזיר: שורות ללשונית הקניות - שורה לכל פריט, כי תהליך הקניות מוסיף כל שורה
           לרשימה כמוצר אחד. רק משימות ששובצו לשותף ושצריך לקנות בשבילן משהו.
           המזהה חייב להיות ייחודי: הפריט הראשון שומר על מזהה הפנייה (Q001),
           והבאים מקבלים מספר (Q001-2, Q001-3).
    """
    return [{"request_id": r["request_id"] + (f"-{n}" if n > 1 else ""), "item": item,
             "added_at": r["processed_at"], "assigned_to_id": r["assigned_to_id"],
             "assigned_to_name": r["assigned_to_name"], "completed_at": r.get("completed_at", "")}
            for r in task_rows if r["status"] == config.STATUS_ASSIGNED
            for n, item in enumerate(split_items(r.get("purchase_item", "")), start=1)]


def push_tasks() -> None:
    """
    שולח לגיליון את כל המשימות והקניות. שולחים תמיד הכול ולא רק את מה שהשתנה:
    שורות קיימות פשוט מתעדכנות, וכך כתיבה שנכשלה פעם אחת מושלמת בפעם הבאה.
    """
    rows = storage.read_csv(config.TASK_LOG_FILE)
    _push(config.SHEET_TAB_TASKS, "request_id",
          [{c: r.get(c, "") for c in assignment.TASK_LOG_COLUMNS} for r in rows])
    _push(config.SHEET_TAB_PURCHASES, "request_id", purchase_rows(rows))


def push_weeks() -> None:
    """
    שולח לגיליון את התורנות של השבוע ושל השבועות הבאים. מראש, כי הסיכום השבועי
    יוצא ביום ראשון בבוקר, לפני שמישהו נכנס לאתר. השבועות הבאים נשמרים רק
    בגיליון ולא בקובץ המקומי, אחרת הם היו נספרים בניקוד של החודש.
    """
    if not _State.ready:
        return
    weeks = rotation.preview_weeks(clock.today(), config.SHEET_WEEKS_AHEAD)
    _push(config.SHEET_TAB_WEEKLY, "row_id",
          [{"row_id": f"{r['week_start']}_{r['chore_id']}", **r} for week in weeks for r in week])


def _push(tab: str, key: str, rows: list[dict]) -> None:
    """כתיבה אחת. תקלה לא עוצרת את האתר: היא מוצגת, והכתיבה תנוסה שוב."""
    if not _State.ready:
        return
    try:
        shared_sheet.upsert(tab, key, rows)
    except shared_sheet.SheetError as e:
        _State.push_failed_at = time.monotonic()
        _State.problem = str(e)
