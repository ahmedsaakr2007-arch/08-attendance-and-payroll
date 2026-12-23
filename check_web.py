"""Check the web build locally: pages load, the API answers, and two visitors
never see each other's data."""
import json
import os
import sys
import threading
import urllib.request
import urllib.parse
import http.cookiejar
from wsgiref.simple_server import make_server, WSGIRequestHandler

sys.path.insert(0, "/workspace/repos/08-attendance-and-payroll")
sys.path.insert(0, "/workspace/repos/08-attendance-and-payroll/api")
import index as adapter  # noqa: E402


class Quiet(WSGIRequestHandler):
    def log_message(self, *a):
        return


srv = make_server("127.0.0.1", 5077, adapter.application, handler_class=Quiet)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:5077"
results = []


def ok(name, cond, detail=""):
    results.append(cond)
    print(("PASS " if cond else "FAIL ") + name + ((" — " + str(detail)) if detail else ""))


class C:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def get(self, path):
        with self.op.open(BASE + path) as r:
            return r.status, r.read().decode()

    def post(self, path, data):
        req = urllib.request.Request(BASE + path, data=json.dumps(data).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with self.op.open(req) as r:
            return r.status, r.read().decode()


a = C()
st, page = a.get("/")
ok("الصفحة بتفتح", st == 200 and "PayTime" in page, st)
ok("الصفحة من غير شريط تجربة", "demo-bar" not in page and "demo-end" not in page)
st, who = a.get("/api/who")
ok("الـ API بيرد", st == 200 and "name" in who, who[:120])
st, home = a.get("/api/home?emp=1")
ok("الصفحة الرئيسية فيها بيانات", st == 200 and len(home) > 50, home[:120])

st, _ = a.post("/api/settings/save", {"company": "ISO-A", "rules": {}})
ok("حفظ إعداد جوه النسخة", st == 200, st)
st, settings_a = a.get("/api/settings")
ok("التغيير ظاهر لصاحبه", "ISO-A" in settings_a, settings_a[:160])

b = C()
st, settings_b = b.get("/api/settings")
ok("الزائر التاني شايف البيانات الأصلية", "Northwind" in settings_b and "ISO-A" not in settings_b, settings_b[:160])
st, page_b = b.get("/")
ok("الزائر التاني بياخد صفحته", st == 200 and len(page_b) > 500)

st, ok_signin = a.post("/api/signin", {"code": "E1001", "pin": "1234"})
ok("الدخول بحساب التجربة بيشتغل", st == 200 and "Nadia" in ok_signin, str(ok_signin)[:80])
try:
    st, bad_signin = a.post("/api/signin", {"code": "E1001", "pin": "0000"})
except Exception as exc:
    st, bad_signin = getattr(exc, "code", 400), str(exc)
ok("الباسورد الغلط مرفوض", st == 400, str(bad_signin)[:80])
st, ended = a.post("/api/__demo/end", {})
ok("زرار إنهاء التجربة بيرد", st == 200 and "ended" in ended, ended[:80])
st, settings_after = a.get("/api/settings")
ok("بعد إنهاء التجربة البيانات رجعت لأصلها", "Northwind" in settings_after and "ISO-A" not in settings_after, settings_after[:120])

st, css = a.get("/kit.css")
ok("الملفات الثابتة بتتخدم", st == 200 and len(css) > 100, st)

srv.shutdown()
print("\n=== %d/%d ===" % (sum(1 for r in results if r), len(results)))
