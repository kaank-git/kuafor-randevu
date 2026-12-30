# Yasin Çetin Kuaför

Görsel Programlama dersi için hazırlanan randevu ve kasa uygulaması. Müşteri hizmetleri seçip uygun saate randevu alabilir. Salon sahibi günlük randevuları, tahsilatları ve ürün stoklarını takip edebilir.

## Windows'ta çalıştırma

Python 3.12 kuruluysa proje klasöründe komut istemini açıp sırayla çalıştırın.

```cmd
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

Sonraki açılışlarda son komut yeterli. İki hesabı aynı anda denemek için ilk pencere açıkken başka bir terminalde `.venv\Scripts\python.exe main.py --ikinci` çalıştırın.

## Örnek hesaplar

| Hesap | Telefon | Parola |
| --- | --- | --- |
| Yönetici | 05000000000 | Salon2026! |
| Deniz | 05550000000 | Deneme26 |
| Ece | 05550000001 | Deneme26 |

İlk açılışta örnek verilerle `ders.db` oluşur. Nakit, kart ve havale seçenekleri salonda alınan ödemeyi kaydeder. Uygulama bankaya bağlanmaz.

## Proje yapısı

- `main.py` PyQt5 ekranlarını ve yerel servisi açar. Aynı klasördeki üç `.ui` dosyası Qt Designer ile düzenlenebilir.
- `servis.py` Flask ile oturumları ve istekleri yönetir.
- `kurallar.py` uygun saatleri, stok hareketlerini ve ödemeleri hesaplar.
- `veritabani.py` SQLite tablolarını `schema.sql` üzerinden oluşturur.
