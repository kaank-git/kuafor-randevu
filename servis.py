from datetime import date, timedelta
import re, secrets, sqlite3
from flask import Flask, request, session, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from veritabani import Database, ROOT
from kurallar import Calendar, Store, Reports, check, name, day, now


class Auth:
    def __init__(self, db):
        self.db = db

    def enter(self, action, p):
        phone = re.sub(r"[ ()-]", "", p["phone"])
        check(
            re.fullmatch("05[0-9]{9}", phone),
            "Telefon 05 ile başlayan 11 rakam olmalı.",
        )
        password = p["password"]
        check(
            isinstance(password, str) and 6 <= len(password) <= 128,
            "Parola 6–128 karakter olmalı.",
        )
        if action == "register":
            self.db.run(
                "INSERT INTO users(first,last,phone,password_hash) VALUES(?,?,?,?)",
                name(p["first"]),
                name(p["last"]),
                phone,
                generate_password_hash(password),
            )
            return {}
        rows = self.db.rows("SELECT * FROM users WHERE phone=?", phone)
        check(
            rows and check_password_hash(rows[0]["password_hash"], password),
            "Telefon veya parola yanlış.",
        )
        user = rows[0]
        session.clear()
        session["uid"] = user["id"]
        session.permanent = True
        return dict(role=user["role"], first=user["first"])


def bekleyenler(db):
    return db.rows("""SELECT b.id,b.day,u.first||' '||u.last AS client,
             group_concat(d.name,', ') AS names,sum(d.price) AS price
             FROM bookings b JOIN users u ON b.customer=u.id JOIN details d ON b.id=d.booking
             LEFT JOIN payments pay ON b.id=pay.booking
             WHERE b.status='Tamamlandı' AND pay.id IS NULL GROUP BY b.id ORDER BY b.day DESC""")


def dispatch(db, action, p):
    if action in ("register", "login"):
        return Auth(db).enter(action, p)
    if action == "logout":
        session.clear()
        return {}
    uid = session.get("uid")
    if not uid:
        return jsonify(error="Yeniden giriş yapın."), 401
    role = db.one("SELECT role FROM users WHERE id=?", uid)["role"]
    cal = Calendar(db)
    store = Store(db)
    if action == "catalog":
        services = db.rows("SELECT * FROM services")
        staff = cal.staff_list()
        if role == "customer":
            services = [s for s in services if s["active"]]
            staff = [{k: t[k] for k in ("id", "first", "last", "skills")} for t in staff if t["active"]]
        return dict(services=services, staff=staff)
    if role == "customer":
        if action == "cancel":
            row = db.one("SELECT * FROM bookings WHERE customer=? AND id=?", uid, p["id"])
            saat = now()
            check(
                (row["day"], row["start"]) > (str(saat.date()), saat.hour * 60 + saat.minute),
                "Sadece gelecek randevular iptal edilebilir.",
            )
            cal.status(row["id"], "İptal edildi")
            return {}
        if action == "mine":
            return cal.bookings(uid)
        if action == "next_day":
            baslangic = date.fromisoformat(p["day"])
            for i in range(1, 15):
                gun = str(baslangic + timedelta(days=i))
                if cal.slots(uid, dict(p, day=gun))["times"]:
                    return dict(day=gun)
            raise ValueError("İki hafta içinde boş saat yok. Başka bir çalışan seçin.")
        if action == "slots":
            return cal.slots(uid, p)
        if action == "book":
            return dict(id=cal.slots(uid, p, True))
        return jsonify(error="Yönetici yetkisi gerekli."), 403
    if role != "admin":
        return jsonify(error="Yetki yok."), 403
    if action == "calendar":
        sonraki = db.run(
            "SELECT day,start FROM bookings WHERE status='Planlandı' AND day>? ORDER BY day,start LIMIT 1",
            day(p["day"]),
        ).fetchone()
        return dict(
            adet=len(bekleyenler(db)),
            sonraki=dict(sonraki) if sonraki else None,
            staff=db.rows("SELECT id,first,last FROM staff"),
            bookings=cal.bookings(dt=day(p["day"])),
        )
    if action == "status":
        cal.status(p["id"], p["status"])
    elif action == "staff":
        return dict(id=cal.save_staff(p))
    elif action in ("service", "product"):
        return dict(id=store.edit(action, p))
    elif action == "inventory":
        return dict(
            products=db.rows("SELECT * FROM products"),
            pending=bekleyenler(db),
            payments=db.rows("SELECT * FROM payments ORDER BY id DESC"),
            history=db.rows(
                """SELECT stamp,sale,name,qty,price FROM sales JOIN items ON sales.id=items.sale ORDER BY sale DESC"""
            ),
        )
    elif action == "receive":
        store.receive(uid, p)
    elif action == "pay":
        return store.odeme_al(uid, p)
    elif action == "report":
        report = Reports(db).summary(p)
        return dict(
            report=report,
            today=cal.bookings(dt=str(now().date())),
            payments=db.rows(
                "SELECT * FROM payments WHERE substr(stamp,1,10) BETWEEN ? AND ? ORDER BY id DESC",
                report["begin"],
                report["finish"],
            ),
        )
    else:
        raise ValueError("Bilinmeyen işlem.")
    return {}


def create_app(path=ROOT / "ders.db"):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secrets.token_hex(32),
        PERMANENT_SESSION_LIFETIME=28800,
        SESSION_COOKIE_SAMESITE="Strict",
        MAX_CONTENT_LENGTH=256000,
    )
    db = Database(path)
    db.init()
    db.conn.close()

    @app.post("/api/<action>")
    def api(action):
        p = request.get_json()
        if not isinstance(p, dict):
            return jsonify(error="JSON nesnesi gerekli."), 400
        db = Database(path)
        try:
            with db.conn:
                # SQLite aynı anda yalnızca bir yazara izin verir.
                writes = {
                    "book",
                    "status",
                    "service",
                    "staff",
                    "product",
                    "pay",
                    "cancel",
                    "receive",
                    "register",
                }
                db.run("BEGIN IMMEDIATE" if action in writes else "BEGIN")
                return dispatch(db, action, p)
        except sqlite3.IntegrityError:
            return (
                jsonify(error="Telefon, ad veya kalem tekrarlı ya da bağlantılı kayıt geçersiz."),
                409,
            )
        except sqlite3.OperationalError:
            return jsonify(error="Veritabanı işlemi başarısız. Yeniden deneyin."), 503
        except ValueError as e:
            return jsonify(error=str(e)), 400
        except (KeyError, TypeError, AttributeError, OverflowError):
            return jsonify(error="Eksik veya geçersiz alan."), 400
        finally:
            db.conn.close()

    return app


if __name__ == "__main__":
    create_app().run(port=5061)
