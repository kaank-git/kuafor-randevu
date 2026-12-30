from datetime import datetime, date
from zoneinfo import ZoneInfo


def now():
    return datetime.now(ZoneInfo("Europe/Istanbul"))


def day(value):
    return date.fromisoformat(value).isoformat()


def check(condition, message="Alanları kontrol edin."):
    if not condition:
        raise ValueError(message)


def number(n, minimum=1, maximum=100000000):
    check(type(n) == int and minimum <= n <= maximum, "Sayısal değer sınır dışında.")
    return n


def name(value):
    check(
        isinstance(value, str) and 0 < len(value.strip()) <= 60,
        "Ad alanı 1–60 karakter olmalı.",
    )
    return value.strip()


def overlaps(a, b, c, d):
    """[a,b) ve [c,d) aralıklarının bitiş anı yeni bir işleme açıktır."""
    return a < d and b > c and c < d


def valid_hours(shift, a, b, leaves):
    if not shift:
        return False
    start, end, pause, resume = shift
    return (
        start <= a < b <= end
        and not overlaps(a, b, pause, resume)
        and not any(overlaps(a, b, x, y) for x, y in leaves)
    )


class Calendar:
    """Personelin çalışma planını ve müşterilerin randevularını yönetir."""

    def __init__(self, db):
        self.db = db

    def staff_list(self):
        people = self.db.rows("SELECT * FROM staff")
        for p in people:
            i = p["id"]
            p["skills"] = [r[0] for r in self.db.run("SELECT service FROM skills WHERE staff=?", i)]
            p["week"] = {
                str(r[0]): list(r[1:])
                for r in self.db.run("SELECT weekday,start,end,pause,resume FROM shifts WHERE staff=?", i)
            }
            p["leaves"] = [
                list(r)
                for r in self.db.run("SELECT day,start,end FROM leaves WHERE staff=? ORDER BY day", i)
            ]
        return people

    def save_staff(self, p):
        i = p.get("id")
        fields = name(p["first"]), name(p["last"]), number(p["active"], 0, 1)
        week = p["week"]
        for k, (a, b, x, y) in week.items():
            check(
                k in list("0123456")
                and all(type(t) == int and t % 15 == 0 for t in (a, b, x, y))
                and 0 <= a <= x <= y <= b <= 1440
                and a < b,
                "Mesai ve mola sırasını kontrol edin. Saatler 15 dk adımlı olmalı.",
            )
        for dt, a, b in p["leaves"]:
            check(
                day(dt) == dt and 0 <= number(a, 0) < number(b) <= 1440,
                "İzin aralığı geçersiz.",
            )
        if i:
            for r in self.db.rows(
                "SELECT * FROM bookings WHERE staff=? AND status='Planlandı' AND day>=?",
                i,
                str(now().date()),
            ):
                shift = week.get(str(date.fromisoformat(r["day"]).weekday()))
                leaves = [(a, b) for dt, a, b in p["leaves"] if dt == r["day"]]
                required = {
                    v[0] for v in self.db.run("SELECT service FROM details WHERE booking=?", r["id"])
                }
                check(
                    fields[2]
                    and required.issubset(p["skills"])
                    and valid_hours(shift, r["start"], r["end"], leaves),
                    f"{r['day']} tarihli #{r['id']} randevusunu önce çözün.",
                )
            self.db.run("UPDATE staff SET first=?,last=?,active=? WHERE id=?", *fields, i)
            for table in ("skills", "shifts", "leaves"):
                self.db.run(f"DELETE FROM {table} WHERE staff=?", i)
        else:
            i = self.db.run("INSERT INTO staff VALUES(NULL,?,?,?)", *fields).lastrowid
        for service in p["skills"]:
            self.db.run("INSERT INTO skills VALUES(?,?)", i, number(service))
        for k, times in week.items():
            self.db.run("INSERT INTO shifts VALUES(?,?,?,?,?,?)", i, int(k), *times)
        for leave in p["leaves"]:
            self.db.run("INSERT INTO leaves VALUES(NULL,?,?,?,?)", i, *leave)
        return i

    def slots(self, user, p, save=False):
        # Seçenekleri gösterirken ve kayıt sırasında aynı hesabı yap.
        dt = day(p["day"])
        staff = number(p["staff"])
        ids = p["services"]
        check(isinstance(ids, list) and ids and len(ids) == len(set(ids)), "Hizmet seçin.")
        services = [
            self.db.one(
                """SELECT s.* FROM services s JOIN skills k ON s.id=k.service
    JOIN staff t ON t.id=k.staff WHERE t.active=1 AND s.active=1 AND k.staff=? AND s.id=?""",
                staff,
                number(i),
            )
            for i in ids
        ]
        duration = sum(s["duration"] for s in services)
        price = sum(s["price"] for s in services)
        shift = self.db.run(
            "SELECT start,end,pause,resume FROM shifts WHERE staff=? AND weekday=?",
            staff,
            date.fromisoformat(dt).weekday(),
        ).fetchone()
        leaves = self.db.rows("SELECT start,end FROM leaves WHERE staff=? AND day=?", staff, dt)
        busy = self.db.rows(
            """SELECT start,end FROM bookings WHERE day=? AND (customer=? OR staff=?)
    AND status IN ('Planlandı','Tamamlandı')""",
            dt,
            user,
            staff,
        )
        blocks = [(r["start"], r["end"]) for r in leaves + busy]
        clock = now()
        times = []
        if shift and dt >= str(clock.date()):
            for a in range(shift[0], shift[1] - duration + 1, 15):
                if dt == str(clock.date()) and a <= clock.hour * 60 + clock.minute:
                    continue
                if valid_hours(shift, a, a + duration, blocks):
                    times.append(a)
        if not save:
            return dict(times=times, price=price, duration=duration)
        # Kayıt isteğinde, yazma kilidi alınmışken aynı hesap tekrarlanır.
        a = number(p["start"], 0)
        check(a in times, "Saat doldu veya uygun değil. Listeyi yenileyin.")
        check(
            p["price"] == price and p["duration"] == duration,
            "Fiyat veya süre değişti. Tekrar seçin.",
        )
        note = p.get("note", "")
        check(
            isinstance(note, str) and len(note) <= 250,
            "Not en fazla 250 karakter olabilir.",
        )
        i = self.db.run(
            "INSERT INTO bookings(customer,staff,day,start,end,note) VALUES(?,?,?,?,?,?)",
            user,
            staff,
            dt,
            a,
            a + duration,
            note,
        ).lastrowid
        for s in services:
            self.db.run(
                "INSERT INTO details VALUES(?,?,?,?,?)",
                i,
                s["id"],
                s["name"],
                s["price"],
                s["duration"],
            )
        return i

    def bookings(self, user=None, dt=None):
        return self.db.rows(
            """SELECT b.*,u.first||' '||u.last AS client,t.first||' '||t.last AS employee,
   group_concat(d.name, ', ') AS names,sum(d.price) AS price,
   CASE WHEN pay.id IS NOT NULL THEN 'Ödendi / '||pay.method
        WHEN b.status='Tamamlandı' THEN 'Bekliyor' ELSE '—' END AS payment FROM bookings b
   JOIN users u ON b.customer=u.id JOIN staff t ON b.staff=t.id JOIN details d ON b.id=d.booking LEFT JOIN payments pay ON pay.booking=b.id
   WHERE (? IS NULL OR b.customer=?) AND (? IS NULL OR b.day=?)
   GROUP BY b.id ORDER BY b.day,b.start""",
            user,
            user,
            dt,
            dt,
        )

    def status(self, i, value):
        check(value in ("İptal edildi", "Tamamlandı", "Gelmedi"))
        row = self.db.one("SELECT * FROM bookings WHERE id=?", i)
        clock = now()
        if value != "İptal edildi":
            check(
                (row["day"], row["start"]) <= (str(clock.date()), clock.hour * 60 + clock.minute),
                "Randevu henüz başlamadı.",
            )
        check(
            self.db.run(
                "UPDATE bookings SET status=? WHERE id=? AND status='Planlandı'",
                value,
                i,
            ).rowcount,
            "Bu işlem zaten sonuçlandı.",
        )


class Store:
    def __init__(self, db):
        self.db = db

    def edit(self, kind, p):
        table, field = ("products", "threshold") if kind == "product" else ("services", "duration")
        extra = number(
            p[field],
            0 if kind == "product" else 1,
            100000 if kind == "product" else 720,
        )
        args = name(p["name"]), number(p["price"], 0), extra, number(p["active"], 0, 1)
        if p.get("id"):
            check(
                self.db.run(
                    f"UPDATE {table} SET name=?,price=?,{field}=?,active=? WHERE id=?",
                    *args,
                    p["id"],
                ).rowcount
            )
            return p["id"]
        return self.db.run(
            f"INSERT INTO {table}(name,price,{field},active) VALUES(?,?,?,?)", *args
        ).lastrowid

    def receive(self, user, p):
        qty = number(p["qty"], 1, 100000)
        check(
            self.db.run(
                "UPDATE products SET stock=stock+? WHERE id=? AND active=1",
                qty,
                p["id"],
            ).rowcount,
            "Aktif ürün seçin.",
        )
        self.db.run(
            "INSERT INTO receipts VALUES(NULL,?,?,?,?)",
            p["id"],
            qty,
            now().isoformat(),
            user,
        )

    def sell(self, user, p):
        token = name(p["token"])
        check(p["cart"] and isinstance(p["cart"], list), "Sepet boş.")
        check(
            not self.db.rows("SELECT id FROM sales WHERE token=?", token),
            "Satış zaten kaydedildi. Geçmişi kontrol edin.",
        )
        i = self.db.run("INSERT INTO sales VALUES(NULL,?,?,?)", now().isoformat(), user, token).lastrowid
        for pid, qty, price in p["cart"]:
            number(qty, 1, 100000)
            row = self.db.one("SELECT * FROM products WHERE id=? AND active=1", number(pid))
            check(row["price"] == price, "Fiyat değişti. Sepeti yenileyin.")
            check(
                self.db.run(
                    "UPDATE products SET stock=stock-? WHERE id=? AND stock>=?",
                    qty,
                    pid,
                    qty,
                ).rowcount,
                "Yetersiz stok • " + row["name"],
            )
            self.db.run("INSERT INTO items VALUES(?,?,?,?,?)", i, pid, row["name"], qty, price)
        return i

    def odeme_al(self, user, p):
        """Hizmeti ve sepetteki ürünleri tek fişte tahsil et."""
        yontem = p["method"]
        check(yontem in ("Nakit", "Kart", "Havale"), "Ödeme yöntemi seçin.")
        randevu = p.get("booking")
        check(randevu is not None or p["cart"], "Randevu veya ürün seçin.")
        toplam = 0
        if randevu is not None:
            kayit = self.db.one("SELECT status FROM bookings WHERE id=?", number(randevu))
            check(kayit["status"] == "Tamamlandı", "Önce hizmeti tamamlayın.")
            check(
                not self.db.rows("SELECT id FROM payments WHERE booking=?", randevu),
                "Bu randevunun ödemesi alınmış.",
            )
            toplam = self.db.one("SELECT SUM(price) AS tutar FROM details WHERE booking=?", randevu)[
                "tutar"
            ]

        # Stok düşümü de aynı SQL işlemindedir. Hata olursa geri alınır.
        satis = None
        if p["cart"]:
            satis = self.sell(user, p)
            toplam += self.db.one("SELECT SUM(price*qty) AS tutar FROM items WHERE sale=?", satis)[
                "tutar"
            ]
        check(toplam == p["total"], "Tutar değişti. Kasayı yenileyin.")
        alinan = number(p["received"], 0, 10**12) if yontem == "Nakit" else toplam
        check(alinan >= toplam, "Alınan nakit yetersiz.")
        fis = self.db.run(
            "INSERT INTO payments VALUES(NULL,?,?,?,?,?,?,?)",
            now().isoformat(),
            user,
            randevu,
            satis,
            yontem,
            toplam,
            alinan,
        ).lastrowid
        return dict(id=fis, total=toplam, change=alinan - toplam)


class Reports:
    def __init__(self, db):
        self.db = db

    def summary(self, p):
        a, b = day(p["begin"]), day(p["finish"])
        check(a <= b, "Tarih sırası hatalı.")
        source = """ FROM bookings b JOIN details d ON b.id=d.booking
    WHERE b.status='Tamamlandı' AND b.day BETWEEN ? AND ? """
        services = self.db.rows(
            "SELECT day,sum(price) AS total" + source + "GROUP BY day ORDER BY day",
            a,
            b,
        )
        counts = self.db.rows(
            "SELECT service,max(name) AS name,count(*) AS qty"
            + source
            + "GROUP BY service ORDER BY qty DESC",
            a,
            b,
        )
        products = self.db.rows(
            """SELECT substr(stamp,1,10) AS day,sum(qty*price) AS total
    FROM sales JOIN items ON sales.id=items.sale WHERE substr(stamp,1,10) BETWEEN ? AND ? GROUP BY day ORDER BY day""",
            a,
            b,
        )
        tahsilatlar = self.db.rows(
            """SELECT method, SUM(total) AS amount FROM payments
               WHERE substr(stamp,1,10) BETWEEN ? AND ? GROUP BY method""",
            a,
            b,
        )
        return dict(
            payments=tahsilatlar,
            begin=a,
            finish=b,
            services=services,
            counts=counts,
            products=products,
            service_total=sum(r["total"] for r in services),
            product_total=sum(r["total"] for r in products),
        )
