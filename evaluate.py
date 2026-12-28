"""
evaluate.py - בדיקת דיוק של שלב ה-AI מול תשובות צפויות (לסעיף הערכת האיכות בדוח).

הסקריפט לא קורא ל-AI בכלל: הוא קורא את התוצאות שכבר נשמרו בהרצות המתועדות
(runs/*/task_log.csv) ומשווה אותן לקובץ התשובות הצפויות
(test_inputs/expected_labels.csv), שנקבע מראש לפי כללי הפרומפט.

שדה ריק בקובץ הצפוי = המקרה לא חד-משמעי, ולכן לא נבדק.
דחיפות נבדקת בשתי דרכים: התאמה מדויקת, והתאמה "בטווח 1" (סביר אנושית).

הרצה:  python evaluate.py                 ההרצות של חלק א (runs/, פרומפט v2)
       python evaluate.py runs_part_b     ההרצות של חלק ב (פרומפט v3, כולל קניות)
פלט:   evaluation.csv באותה תיקייה (שורה לכל פנייה) + סיכום בחלון הפקודה.
"""

import sys
from pathlib import Path

import config
from src import storage

sys.stdout.reconfigure(encoding="utf-8")

EXPECTED_FILE = config.BASE_DIR / "test_inputs" / "expected_labels.csv"
RUNS_DIR = config.BASE_DIR / (sys.argv[1] if len(sys.argv) > 1 else "runs")
OUTPUT_FILE = RUNS_DIR / "evaluation.csv"
COLUMNS = ["request_id", "run", "model", "request_text",
           "expected_domain", "got_domain", "domain_ok",
           "expected_responsibility", "got_responsibility", "responsibility_ok",
           "expected_urgency", "got_urgency", "urgency_ok", "urgency_within_1", "reason"]
PURCHASE_COLUMNS = ["expected_purchase", "got_purchase", "purchase_ok"]


def load_results() -> dict:
    """אוסף את כל שורות יומן המטלות מכל ההרצות המתועדות, לפי מזהה פנייה."""
    results = {}
    for log in sorted(RUNS_DIR.glob("*/task_log.csv")):
        models = {r["request_id"]: r["model"]
                  for r in storage.read_csv(log.parent / "ai_raw_log.csv")}
        for row in storage.read_csv(log):
            results[row["request_id"]] = dict(row, run=log.parent.name,
                                              model=models.get(row["request_id"], ""))
    return results


def main() -> None:
    expected = storage.read_csv(EXPECTED_FILE)
    results = load_results()
    rows = []
    for e in expected:
        got = results.get(e["request_id"])
        if not got:
            print(f"  {e['request_id']}: אין תוצאה בהרצות - דילוג")
            continue
        row = {"request_id": e["request_id"], "run": got["run"], "model": got["model"],
               "request_text": got["request_text"], "reason": e["reason"]}
        for field in ("domain", "responsibility", "urgency"):
            want, have = e[f"expected_{field}"], got.get(field, "")
            row[f"expected_{field}"], row[f"got_{field}"] = want, have
            row[f"{field}_ok"] = "" if not want else ("yes" if want == have else "no")
        if e["expected_urgency"] and got.get("urgency"):
            row["urgency_within_1"] = ("yes" if abs(int(e["expected_urgency"]) - int(got["urgency"])) <= 1
                                       else "no")
        else:
            row["urgency_within_1"] = ""
        # קנייה: "no" = לא אמור להיות פריט. אחרת כל הפריטים הצפויים (מופרדים ב-+)
        # חייבים להופיע בתשובה. בהרצות של חלק א השדה עוד לא היה קיים
        if "purchase_item" in got:
            row["expected_purchase"] = e["expected_purchase"]
            row["got_purchase"] = got["purchase_item"] or "no"
            if e["expected_purchase"] == "no":
                found_all = not got["purchase_item"]
            else:
                found_all = all(x in got["purchase_item"] for x in e["expected_purchase"].split("+"))
            row["purchase_ok"] = "" if not e["expected_purchase"] else "yes" if found_all else "no"
        rows.append(row)

    with_purchases = any("purchase_ok" in r for r in rows)
    storage.write_csv(OUTPUT_FILE, rows, COLUMNS + (PURCHASE_COLUMNS if with_purchases else []))

    print(f"נבדקו {len(rows)} פניות מול תשובות צפויות:")
    for label, key in [("תחום", "domain_ok"), ("אחריות", "responsibility_ok"),
                       ("דחיפות - התאמה מדויקת", "urgency_ok"),
                       ("דחיפות - בטווח 1", "urgency_within_1"),
                       ("פריטים לקנייה", "purchase_ok")]:
        checked = [r for r in rows if r.get(key)]
        good = sum(r[key] == "yes" for r in checked)
        pct = f"{100 * good / len(checked):.0f}%" if checked else "-"
        print(f"  {label:<24} {good}/{len(checked)}  ({pct})")
    misses = [r for r in rows if "no" in (r["domain_ok"], r["responsibility_ok"], r["urgency_ok"],
                                    r.get("purchase_ok"))]
    if misses:
        print("אי-התאמות:")
        for r in misses:
            parts = [f"{f}: צפוי {r['expected_' + f]}, התקבל {r['got_' + f]}"
                     for f in ("domain", "responsibility", "urgency", "purchase") if r.get(f"{f}_ok") == "no"]
            print(f"  {r['request_id']} ({r['request_text'][:40]}): {'; '.join(parts)}")
    print(f"הפירוט נשמר ב-{OUTPUT_FILE.relative_to(config.BASE_DIR)}")


if __name__ == "__main__":
    main()
