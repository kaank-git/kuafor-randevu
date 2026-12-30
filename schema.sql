CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, first TEXT NOT NULL, last TEXT NOT NULL,
 phone TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
 role TEXT DEFAULT 'customer' CHECK(role IN ('customer','admin')));
CREATE TABLE IF NOT EXISTS staff(
 id INTEGER PRIMARY KEY, first TEXT NOT NULL, last TEXT NOT NULL, active INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS services(
 id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, price INTEGER NOT NULL CHECK(price>=0),
 duration INTEGER NOT NULL CHECK(duration>0), active INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS skills(
 staff INTEGER REFERENCES staff, service INTEGER REFERENCES services, PRIMARY KEY(staff,service));
CREATE TABLE IF NOT EXISTS shifts(
 staff INTEGER REFERENCES staff, weekday INTEGER, start INTEGER, end INTEGER,
 pause INTEGER, resume INTEGER, PRIMARY KEY(staff,weekday));
CREATE TABLE IF NOT EXISTS leaves(
 id INTEGER PRIMARY KEY, staff INTEGER REFERENCES staff, day TEXT, start INTEGER, end INTEGER);
CREATE TABLE IF NOT EXISTS bookings(
 id INTEGER PRIMARY KEY, customer INTEGER REFERENCES users, staff INTEGER REFERENCES staff,
 day TEXT NOT NULL, start INTEGER, end INTEGER, note TEXT,
 status TEXT DEFAULT 'Planlandı' CHECK(status IN ('Planlandı','Tamamlandı','İptal edildi','Gelmedi')));
CREATE INDEX IF NOT EXISTS calendar ON bookings(day,staff,start);
CREATE TABLE IF NOT EXISTS details(
 booking INTEGER REFERENCES bookings, service INTEGER REFERENCES services,
 name TEXT, price INTEGER, duration INTEGER, PRIMARY KEY(booking,service));
CREATE TABLE IF NOT EXISTS products(
 id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, price INTEGER CHECK(price>=0),
 stock INTEGER DEFAULT 0 CHECK(stock>=0), threshold INTEGER, active INTEGER);
CREATE TABLE IF NOT EXISTS receipts(
 id INTEGER PRIMARY KEY, product INTEGER REFERENCES products, qty INTEGER CHECK(qty>0),
 stamp TEXT, admin INTEGER REFERENCES users);
CREATE TABLE IF NOT EXISTS sales(
 id INTEGER PRIMARY KEY, stamp TEXT, admin INTEGER REFERENCES users, token TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS items(
 sale INTEGER REFERENCES sales, product INTEGER REFERENCES products, name TEXT,
 qty INTEGER CHECK(qty>0), price INTEGER, PRIMARY KEY(sale,product));

-- Bir tamamlanmış randevu yalnız bir kez ödenebilir.
-- Ürün satışı, hizmet ödemesi veya ikisi aynı fişte bulunabilir.
CREATE TABLE IF NOT EXISTS payments(
 id INTEGER PRIMARY KEY, stamp TEXT NOT NULL, admin INTEGER REFERENCES users,
 booking INTEGER UNIQUE REFERENCES bookings, sale INTEGER UNIQUE REFERENCES sales,
 method TEXT NOT NULL CHECK(method IN ('Nakit','Kart','Havale')),
 total INTEGER NOT NULL CHECK(total>=0), received INTEGER NOT NULL CHECK(received>=total),
 CHECK(booking IS NOT NULL OR sale IS NOT NULL));
