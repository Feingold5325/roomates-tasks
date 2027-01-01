"""
בדיקות לחיבור לגיליון המשותף, מול גיליון מדומה (fake_sheet.py) ועל תיקייה זמנית.
הרצה:  python -m unittest discover tests -v
"""

import logging
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

import config
from src import assignment, clock, pipeline, rotation, shared_sheet, storage, sync

sys.path.insert(0, str(Path(__file__).parent))
from fake_sheet import CODE, FakeSheet  # noqa: E402

FILES = ["ROOMMATES_FILE", "SHEET_ROOMMATES_FILE", "WEEKLY_SCHEDULE_FILE", "TASK_LOG_FILE",
         "LANDLORD_MESSAGES_FILE", "SCORES_FILE", "WEEKLY_MESSAGE_FILE", "RUN_LOG_FILE",
         "REQUESTS_INBOX_FILE", "AI_RAW_LOG_FILE"]


def ai(resp="roommates", item="", effort=1):
    return {"domain": "electrical", "responsibility": resp, "urgency": 2, "effort": effort,
            "draft": "תיאור", "purchase_item": item}


class SheetCase(unittest.TestCase):
    """דירה עם 3 דיירים, ולכן עם פחות דיירים ממטלות שבועיות (5)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.saved = {name: getattr(config, name) for name in FILES}
        for name in FILES:
            setattr(config, name, self.tmp / Path(self.saved[name]).name)
        self.sheet = FakeSheet({
            "דיירים": [{"tenant_id": "T1", "name": "דנה"}, {"tenant_id": "T2", "name": "יואב"},
                       {"tenant_id": "T3", "name": "מאיה"}],
            "הדירה_שלנו": [{"כתובת": "רחוב הבדיקה 1", "טלפון בעל הדירה": "000"}],
            "משימות": [], "קניות": [], "תורנות": []})
        patches = [
            mock.patch.dict(os.environ, {config.SHEET_URL_ENV_VAR: self.sheet.url,
                                         config.SHEET_CODE_ENV_VAR: CODE}),
            mock.patch.object(config, "SHEET_RETRY_WAIT_SECONDS", 0),
            mock.patch.object(config, "SHEET_REFRESH_SECONDS", -1),   # לבדוק בכל טעינה
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.new_server()

    def tearDown(self):
        self.sheet.close()
        for name, value in self.saved.items():
            setattr(config, name, value)
        shutil.rmtree(self.tmp)
        self.reset_state()

    @staticmethod
    def reset_state():
        s = sync._State
        s.ready, s.tenants_checked, s.push_failed_at, s.problem = False, 0.0, 0.0, ""
        s.apartment, s.skipped_ids = {}, set()

    def new_server(self):
        """מדמה שרת שעלה מחדש: הקבצים נמחקו, והזיכרון ריק."""
        for name in FILES:
            getattr(config, name).unlink(missing_ok=True)
        self.reset_state()

    def open_site(self):
        """מה ש-app.py עושה בכל טעינת עמוד."""
        if sync.open_page():
            pipeline.run_weekly(clock.today(), source="auto")

    def send(self, text, classification):
        """פנייה מהטופס, בלי קריאה אמיתית ל-AI."""
        rid = pipeline.add_request_to_inbox("T1", text)
        request = next(r for r in storage.read_csv(config.REQUESTS_INBOX_FILE)
                       if r["request_id"] == rid)
        assignment.process_requests([(request, classification, [])],
                                    rotation.load_active_roommates())
        sync.push_tasks()
        return rid

    def tab(self, name, key="request_id"):
        return {r[key]: r for r in self.sheet.tabs[name]}


class TestRestore(SheetCase):
    def test_everything_comes_back_after_restart(self):
        self.open_site()
        a = self.send("נשרפה הנורה", ai(item="נורה"))
        b = self.send("הדוד לא מחמם", ai("landlord", effort=3))
        c = self.send("הסלון מבולגן", ai())
        pipeline.mark_done(a)
        pipeline.mark_landlord_sent(b)
        before = {f: storage.read_csv(getattr(config, f)) for f in
                  ("TASK_LOG_FILE", "LANDLORD_MESSAGES_FILE", "SCORES_FILE", "WEEKLY_SCHEDULE_FILE",
                   "REQUESTS_INBOX_FILE")}
        self.new_server()
        self.open_site()
        for f, rows in before.items():
            self.assertEqual(storage.read_csv(getattr(config, f)), rows, f)
        self.assertEqual([a, b, c], ["Q001", "Q002", "Q003"])
        self.assertEqual(self.send("עוד פנייה", ai()), "Q004")      # המספור ממשיך, לא דורס
        self.assertEqual(len(self.sheet.tabs["משימות"]), 4)

    def test_no_writing_before_restore(self):
        """בלי שחזור שהצליח לא נכתב כלום לגיליון, ושורת הפקודה אף פעם לא כותבת."""
        storage.write_csv(config.ROOMMATES_FILE, [{"roommate_id": "R1", "name": "א", "active": "yes"}],
                          ["roommate_id", "name", "active"])
        self.send("בדיקה מקומית", ai(item="נורה"))
        pipeline.run_weekly(clock.today())
        self.assertEqual(self.sheet.calls, [])

    def test_site_stops_when_sheet_is_down_at_start(self):
        self.sheet.broken = True
        with self.assertRaises(shared_sheet.SheetError):
            sync.open_page()
        self.sheet.broken = False
        self.open_site()                                        # "נסה שוב" מצליח
        self.assertEqual(sync.problem(), "")

    def test_row_with_changed_date_format_is_skipped_but_its_id_is_kept(self):
        self.open_site()
        self.send("ראשונה", ai())
        self.send("שנייה", ai())
        self.sheet.tabs["משימות"][1]["submitted_at"] = "2026-12-26T22:00:00.000Z"
        self.new_server()
        self.open_site()
        self.assertIn("Q002", sync.problem())
        self.assertEqual(self.send("שלישית", ai()), "Q003")
        self.assertEqual(self.tab("משימות")["Q002"]["request_text"], "שנייה")   # לא נדרסה

    def test_local_log_is_backed_up(self):
        storage.write_csv(config.TASK_LOG_FILE, [{"request_id": "Q050"}], assignment.TASK_LOG_COLUMNS)
        self.open_site()
        backup = storage.read_csv(self.tmp / "task_log_before_sheet.csv")
        self.assertEqual(backup[0]["request_id"], "Q050")
        self.assertEqual(self.sheet.tabs["משימות"], [])          # נתונים מקומיים לא זולגים לגיליון


class TestTenantsAndWeeks(SheetCase):
    def test_weeks_ahead_are_in_the_sheet_only(self):
        self.open_site()
        this_week = rotation.week_start_of(clock.today()).isoformat()
        weeks = {r["week_start"] for r in self.sheet.tabs["תורנות"]}
        self.assertEqual(len(weeks), config.SHEET_WEEKS_AHEAD)
        self.assertEqual(min(weeks), this_week)
        local = {r["week_start"] for r in storage.read_csv(config.WEEKLY_SCHEDULE_FILE)}
        self.assertEqual(local, {this_week})                    # אחרת הניקוד היה מתנפח
        self.new_server()
        self.open_site()
        local = {r["week_start"] for r in storage.read_csv(config.WEEKLY_SCHEDULE_FILE)}
        self.assertEqual(local, {this_week})

    def test_every_chore_is_shown_when_there_are_fewer_roommates(self):
        self.open_site()
        counts = [len(pipeline.tasks_of(t, clock.today())["weekly"]) for t in ("T1", "T2", "T3")]
        self.assertEqual(sorted(counts), [1, 2, 2])

    def set_tenants(self, n):
        self.sheet.tabs["דיירים"][:] = [{"tenant_id": f"T{i}", "name": f"דייר {i}"}
                                        for i in range(1, n + 1)]

    def test_rotation_works_for_1_to_12_tenants(self):
        """כל מטלה משובצת בכל שבוע, ואחרי n שבועות כל דייר עשה כל מטלה פעם אחת."""
        chores = {c["chore_id"] for c in rotation.load_chores()}
        for n in range(1, 13):
            with self.subTest(tenants=n):
                self.set_tenants(n)
                self.open_site()
                rows = self.sheet.tabs["תורנות"]
                self.assertEqual(len(rows), len(chores) * config.SHEET_WEEKS_AHEAD)
                for week in {r["week_start"] for r in rows}:
                    self.assertEqual({r["chore_id"] for r in rows if r["week_start"] == week}, chores)
                turns = [(r["roommate_id"], r["chore_id"])
                         for week in rotation.preview_weeks(clock.today(), n) for r in week]
                self.assertEqual(sorted(turns), sorted((f"T{i}", c) for i in range(1, n + 1)
                                                       for c in chores))
                a = self.send("הסלון מבולגן", ai())
                self.assertIn(self.tab("משימות")[a]["assigned_to_id"],
                              {f"T{i}" for i in range(1, n + 1)})

    def test_from_5_tenants_to_2(self):
        """מי שירד מהרשימה יוצא מהתורנות ומהניקוד. המשימות והשבועות שעברו נשארים על שמו."""
        # תאריך קבוע: בשבוע שבין שני חודשים הניקוד מתאפס, והשיבוץ הצפוי היה משתנה
        frozen = mock.patch.object(clock, "now", lambda: datetime(2026, 12, 30, 12, 0))
        frozen.start()
        self.addCleanup(frozen.stop)
        self.set_tenants(5)
        self.open_site()
        last_week = [dict(r, week_start=(rotation.week_start_of(clock.today())
                                         - timedelta(weeks=1)).isoformat())
                     for r in storage.read_csv(config.WEEKLY_SCHEDULE_FILE)]
        this_week = storage.read_csv(config.WEEKLY_SCHEDULE_FILE)
        storage.write_csv(config.WEEKLY_SCHEDULE_FILE, last_week + this_week,
                          rotation.SCHEDULE_COLUMNS)
        a = self.send("הסלון מבולגן", ai())
        self.assertEqual(self.tab("משימות")[a]["assigned_to_id"], "T4")    # הכי מעט נקודות
        self.set_tenants(2)
        self.open_site()
        self.assertEqual({r["roommate_id"] for r in self.sheet.tabs["תורנות"]}, {"T1", "T2"})
        self.assertEqual({r["roommate_id"] for r in storage.read_csv(config.SCORES_FILE)},
                         {"T1", "T2"})
        self.assertEqual([r for r in storage.read_csv(config.WEEKLY_SCHEDULE_FILE)
                          if r["week_start"] == last_week[0]["week_start"]], last_week)
        self.assertEqual(self.tab("משימות")[a]["assigned_to_id"], "T4")
        b = self.send("עוד פנייה", ai())
        self.assertIn(self.tab("משימות")[b]["assigned_to_id"], {"T1", "T2"})

    def test_site_when_there_are_more_tenants_than_chores(self):
        """מי שאין לו מטלה השבוע רואה את זה, והוא מופיע בטבלת השבועות הקרובים."""
        logging.disable(logging.WARNING)            # אזהרות של Streamlit שלא קשורות לבדיקה
        self.addCleanup(logging.disable, logging.NOTSET)
        self.set_tenants(12)
        app = AppTest.from_file(str(config.BASE_DIR / "app.py"), default_timeout=60).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.table[0].value), 12)
        busy = {r["roommate_id"] for r in storage.read_csv(config.WEEKLY_SCHEDULE_FILE)}
        free = next(f"T{i}" for i in range(1, 13) if f"T{i}" not in busy)
        app.selectbox(key="me").set_value(free).run()
        self.assertIn("אין לך מטלה קבועה השבוע.", [c.value for c in app.caption])

    def test_tenant_change_updates_the_rotation(self):
        self.open_site()
        self.sheet.tabs["דיירים"][:] = [{"tenant_id": "T8", "name": "נוגה"},
                                        {"tenant_id": "T9", "name": "עומר"}]
        self.open_site()
        self.assertEqual({r["roommate_name"] for r in storage.read_csv(config.WEEKLY_SCHEDULE_FILE)},
                         {"נוגה", "עומר"})
        self.assertEqual({r["roommate_name"] for r in self.sheet.tabs["תורנות"]}, {"נוגה", "עומר"})

    def test_tenant_change_while_server_was_down(self):
        self.open_site()
        self.sheet.tabs["דיירים"].pop()
        self.new_server()
        self.open_site()
        names = {r["roommate_name"] for r in storage.read_csv(config.WEEKLY_SCHEDULE_FILE)}
        self.assertEqual(names, {"דנה", "יואב"})

    def test_no_tenants_or_duplicate_ids(self):
        self.sheet.tabs["דיירים"].append({"tenant_id": "T1", "name": "כפול"})
        with self.assertRaisesRegex(shared_sheet.SheetError, "אותו מזהה"):
            sync.open_page()
        self.sheet.tabs["דיירים"].clear()
        with self.assertRaisesRegex(shared_sheet.SheetError, "לבחור דירה"):
            sync.open_page()


class TestPushing(SheetCase):
    def test_purchases_only_for_roommate_tasks(self):
        self.open_site()
        a = self.send("נשרפה הנורה", ai(item="נורה"))
        self.send("המזגן מת", ai("landlord", item="מזגן"))      # גם אם ה-AI טעה - הקוד לא רושם
        self.send("הסלון מבולגן", ai())
        self.assertEqual(list(self.tab("קניות")), [a])
        self.assertEqual(self.tab("קניות")[a]["item"], "נורה")

    def test_every_item_gets_its_own_row(self):
        self.open_site()
        a = self.send("נגמר נייר האלומיניום וגם אין סבון ידיים",
                      ai(item="נייר אלומיניום, סבון ידיים"))
        b = self.send("נשרפה נורה", ai(item="נורה"))
        items = {k: r["item"] for k, r in self.tab("קניות").items()}
        self.assertEqual(items, {a: "נייר אלומיניום", f"{a}-2": "סבון ידיים", b: "נורה"})
        pipeline.mark_done(a)
        done = {k: bool(r["completed_at"]) for k, r in self.tab("קניות").items()}
        self.assertEqual(done, {a: True, f"{a}-2": True, b: False})
        self.new_server()
        self.open_site()
        self.assertEqual(self.send("נגמר הסבון", ai(item="סבון")), "Q003")
        self.assertEqual(len(self.tab("קניות")), 4)

    def test_split_items(self):
        for text, expected in [("נורה", ["נורה"]), ("", []), (" , ", []),
                               ("חלב, ביצים,לחם", ["חלב", "ביצים", "לחם"]),
                               ("קולה 1,5 ליטר, מים", ["קולה 1,5 ליטר", "מים"]),
                               ("סבון, סבון", ["סבון"])]:
            self.assertEqual(sync.split_items(text), expected)

    def test_row_written_before_the_split_is_replaced(self):
        self.open_site()
        a = self.send("נגמר נייר האלומיניום וגם אין סבון ידיים",
                      ai(item="נייר אלומיניום, סבון ידיים"))
        self.sheet.tabs["קניות"][:] = [{**self.tab("קניות")[a], "item": "נייר אלומיניום, סבון ידיים"}]
        sync.push_tasks()
        self.assertEqual([r["item"] for r in self.sheet.tabs["קניות"]], ["נייר אלומיניום", "סבון ידיים"])

    def test_other_columns_in_the_sheet_are_kept(self):
        """תהליך 1 יכול לסמן ליד הפריט שהוא נקנה, והעדכון שלנו לא מוחק את זה."""
        self.open_site()
        a = self.send("נשרפה הנורה", ai(item="נורה"))
        self.tab("קניות")[a]["נקנה"] = "כן"
        pipeline.mark_done(a)
        self.assertEqual(self.tab("קניות")[a]["נקנה"], "כן")
        self.assertTrue(self.tab("קניות")[a]["completed_at"])
        self.assertTrue(self.tab("משימות")[a]["completed_at"])

    def test_failed_write_is_shown_and_completed_later(self):
        self.open_site()
        self.sheet.broken = True
        a = self.send("נשרפה הנורה", ai(item="נורה"))            # האתר ממשיך לעבוד
        self.assertNotEqual(sync.problem(), "")
        self.assertEqual(self.sheet.tabs["משימות"], [])
        self.sheet.broken = False
        self.open_site()
        self.assertEqual(sync.problem(), "")
        self.assertIn(a, self.tab("משימות"))
        self.assertIn(a, self.tab("קניות"))

    def test_text_that_looks_like_a_formula(self):
        self.open_site()
        a = self.send('=IMPORTXML("http://x","//a")', ai())
        self.assertFalse(self.tab("משימות")[a]["request_text"].startswith("="))

    def test_wrong_code_and_errors_never_show_the_address(self):
        with mock.patch.dict(os.environ, {config.SHEET_CODE_ENV_VAR: "wrong"}):
            with self.assertRaises(shared_sheet.SheetError) as e:
                sync.open_page()
        self.assertIn("קוד שגוי", str(e.exception))
        for bad in ("http://127.0.0.1:9/secret", "not-an-address-secret"):
            with mock.patch.dict(os.environ, {config.SHEET_URL_ENV_VAR: bad}):
                with self.assertRaises(shared_sheet.SheetError) as e:
                    sync.open_page()
            self.assertNotIn("secret", str(e.exception))


if __name__ == "__main__":
    unittest.main()
