"""SQLite tablolarını ve yalnızca ilk çalıştırmada sunum verilerini hazırlar."""

from datetime import timedelta
from pathlib import Path
import sqlite3, os
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parent


class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(path, timeout=6)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")

    def run(self, sql, *args):
        return self.conn.execute(sql, args)

    def rows(self, sql, *args):
        return [dict(r) for r in self.run(sql, *args)]

    def one(self, sql, *args):
        row = self.run(sql, *args).fetchone()
        if not row:
            raise ValueError("Kayıt bulunamadı.")
        return dict(row)

    def init(self):
        self.conn.executescript((ROOT / "schema.sql").read_text(encoding="utf8"))
        if self.rows("SELECT id FROM users"):
            return

        with self.conn:
            self.ornekler()

    def ornekler(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        bugun = datetime.now(ZoneInfo("Europe/Istanbul")).date()
        for ad, soyad, tel, parola, rol in [
            ("Salon", "Yönetimi", "05000000000", os.getenv("ADMIN_PASSWORD", "Salon2026!"), "admin"),
            ("Deniz", "Aydın", "05550000000", "Deneme26", "customer"),
            ("Ece", "Demir", "05550000001", "Deneme26", "customer"),
        ]:
            self.run(
                "INSERT INTO users VALUES(NULL,?,?,?,?,?)",
                ad,
                soyad,
                tel,
                generate_password_hash(parola),
                rol,
            )

        # Ücretleri kuruş, süreleri dakika cinsinden tutuyoruz.
        hizmetler = [
            ("Saç kesimi", 45000, 45),
            ("Sakal tıraşı", 15000, 15),
            ("Saç bakımı", 35000, 30),
            ("Yüz bakımı", 25000, 30),
            ("Çocuk kesimi", 30000, 30),
            ("Fön", 18000, 15),
            ("Saç boyama", 85000, 90),
            ("Keratin bakımı", 110000, 90),
            ("Saç yıkama", 10000, 15),
            ("Kaş şekillendirme", 12000, 15),
            ("Damat tıraşı", 150000, 90),
            ("Sakal boyama", 30000, 30),
            ("Ense düzeltme", 10000, 15),
            ("Saç örgüsü", 55000, 45),
            ("Maşa", 40000, 45),
            ("Saç derisi bakımı", 40000, 30),
        ]
        self.conn.executemany("INSERT INTO services VALUES(NULL,?,?,?,1)", hizmetler)
        ekip = [
            ("Yasin", "Çetin", [1, 2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 16]),
            ("Çetin", "Kaya", [1, 2, 3, 5, 6, 9, 11, 12, 13]),
            ("Elif", "Akın", [1, 3, 4, 5, 6, 7, 8, 9, 10, 14, 15, 16]),
        ]
        for i, (ad, soyad, yetenekler) in enumerate(ekip, 1):
            self.run("INSERT INTO staff VALUES(?,?,?,1)", i, ad, soyad)
            for gun in range(6):
                self.run("INSERT INTO shifts VALUES(?,?,540,1140,720,780)", i, gun)
            for hizmet in yetenekler:
                self.run("INSERT INTO skills VALUES(?,?)", i, hizmet)

        self.conn.executemany(
            "INSERT INTO products VALUES(NULL,?,?,?,?,1)",
            [
                ("Şampuan", 25000, 12, 5),
                ("Yüz maskesi", 8000, 3, 5),
                ("Saç spreyi", 18500, 8, 3),
                ("Sakal yağı", 21000, 10, 3),
                ("Mat wax", 19000, 9, 2),
            ],
        )

        # Sunumda saat kaç olursa olsun kasada bir hizmet hazır olsun.
        dun = bugun - timedelta(days=2 if bugun.weekday() == 0 else 1)
        yarin = bugun + timedelta(days=2 if bugun.weekday() == 5 else 1)
        for gun, durum in [(dun, "Tamamlandı"), (yarin, "Planlandı")]:
            no = self.run(
                "INSERT INTO bookings VALUES(NULL,2,1,?,585,645,?,?)",
                str(gun),
                "Üstler uzun kalsın.",
                durum,
            ).lastrowid
            self.run(
                "INSERT INTO details SELECT ?,id,name,price,duration FROM services WHERE id IN (1,2)", no
            )
