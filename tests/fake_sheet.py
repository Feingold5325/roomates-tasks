"""
fake_sheet.py - גיליון מדומה לבדיקות: שרת קטן במחשב, שעונה כמו הסקריפט של הגיליון.

הוא תומך בדיוק בשתי הפעולות שהמערכת שולחת (ראו src/shared_sheet.py), ומחזיר
את התשובה דרך הפניה לכתובת אחרת (302), כי כך עונים סקריפטים של Google.
כך אפשר לבדוק את החיבור בלי לגעת בגיליון האמיתי.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CODE = "test-code"


class FakeSheet:
    def __init__(self, tabs: dict | None = None):
        self.tabs = tabs or {}        # {שם לשונית: [שורות]}
        self.calls = []               # [(פעולה, לשונית)]
        self.broken = False           # True = הגיליון "נפל" ומחזיר דף שגיאה
        self._answers = {}
        sheet = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                answer = "<html>error</html>" if sheet.broken else json.dumps(sheet.handle(body))
                key = str(len(sheet._answers))
                sheet._answers[key] = answer
                self.send_response(302)
                self.send_header("Location", f"/answer/{key}")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self):
                data = sheet._answers[self.path.rsplit("/", 1)[1]].encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/exec"
        # בדיקה תכופה אם צריך להיסגר, כדי שהבדיקות לא יחכו חצי שנייה על כל סגירה
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()

    def handle(self, body: dict) -> dict:
        if body.get("code") != CODE:
            return {"ok": False, "error": "קוד שגוי"}
        action, tab = body["action"], body["tab"]
        self.calls.append((action, tab))
        if tab not in self.tabs:
            return {"ok": False, "error": f"אין לשונית בשם {tab}"}
        rows = self.tabs[tab]
        if action == "read":
            return {"ok": True, "rows": rows}
        for new in body["rows"]:
            old = next((r for r in rows if r.get(body["key"]) == new[body["key"]]), None)
            if old is None:
                rows.append(dict(new))
            else:
                old.update(new)
        return {"ok": True}

    def close(self):
        self.server.shutdown()
        self.server.server_close()
