import sys
from pathlib import Path
from threading import Thread
from uuid import uuid4
import requests
from werkzeug.serving import make_server
from PyQt5 import uic
from PyQt5.QtCore import Qt, QDate, QTime, QLocale, QSize
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QApplication,
    QPushButton,
    QButtonGroup,
    QListView,
    QMessageBox,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QListWidgetItem,
    QDateEdit,
    QHeaderView,
    QAbstractItemView,
    QVBoxLayout,
)
from servis import create_app
from kurallar import now

UI = Path(__file__).parent
ADRES = "http://127.0.0.1:5061/api/"
RENK = {"Planlandı": "#ffedc6", "Tamamlandı": "#bce6d5", "Gelmedi": "#e5dcf4", "İptal edildi": "#ffd5ce"}


def tl(kurus):
    if kurus % 100 == 0:
        return f"{kurus//100:,} TL".replace(",", ".")
    return f"{kurus/100:,.2f}".replace(",", " ").replace(".", ",") + " TL"


def saat(dk):
    return f"{dk//60:02}:{dk%60:02}"


def dakika(kutu):
    return kutu.time().msecsSinceStartOfDay() // 60000


def tarih(kutu):
    return kutu.date().toString(Qt.ISODate)


def secilenler(liste):
    return [
        liste.item(i).data(Qt.UserRole)
        for i in range(liste.count())
        if liste.item(i).checkState() == Qt.Checked
    ]


def kutucuk(liste, hizmet, secili, aciklama=""):
    satir = QListWidgetItem(hizmet["name"] + aciklama)
    satir.setData(Qt.UserRole, hizmet["id"])
    satir.setCheckState(Qt.Checked if secili else Qt.Unchecked)
    liste.addItem(satir)


def tablo(w, basliklar, satirlar):
    w.setShowGrid(False)
    w.verticalHeader().setDefaultSectionSize(43)
    w.setColumnCount(len(basliklar))
    w.setHorizontalHeaderLabels(basliklar)
    w.setRowCount(len(satirlar))
    for i, satir in enumerate(satirlar):
        for j, deger in enumerate(satir):
            hucre = QTableWidgetItem(str(deger))
            hucre.setToolTip(str(deger))
            if deger in RENK:
                hucre.setBackground(QColor(RENK[deger]))
            w.setItem(i, j, hucre)
    w.resizeColumnsToContents()
    w.horizontalHeader().setStretchLastSection(True)


def randevular(w, kayitlar):
    gunluk = w.objectName() == "records"
    baslik = ["Saat", "Müşteri"] if gunluk else ["Tarih", "Saat"]
    satirlar = []
    for r in kayitlar:
        aralik = saat(r["start"]) + " – " + saat(r["end"])
        gun = QDate.fromString(r["day"], Qt.ISODate).toString("dd.MM.yyyy")
        ilk = [aralik, r["client"]] if gunluk else [gun, aralik]
        satirlar.append(
            ilk + [r["names"], r["employee"], tl(r["price"]), r["status"], r["payment"], r["note"]]
        )
    tablo(w, baslik + ["Hizmet", "Personel", "Tutar", "Durum", "Ödeme", "Not"], satirlar)


class Pencere:
    def __init__(self):

        self.oturum = requests.Session()
        self.oturum.trust_env = False
        self.giris_ekrani()

    def giris_ekrani(self):
        self.form("giris")
        self.bagla(self.u.login.clicked, self.giris)
        self.bagla(self.u.password.returnPressed, self.giris)
        self.bagla(self.u.register.clicked, self.kayit)

    def form(self, ad):
        # Her ekranda Designer dosyasındaki objectName ile bileşene ulaşılır.
        self.u = uic.loadUi(str(UI / (ad + ".ui")))
        if ad == "giris":
            self.u.resize(440, 490)
        else:
            self.u.resize(1090, 690)
        for w in self.u.findChildren(QDateEdit):
            w.setDate(QDate.currentDate())
        for w in self.u.findChildren(QLabel):
            w.setTextFormat(Qt.PlainText)
        for w in self.u.findChildren(QTableWidget):
            w.setEditTriggers(QAbstractItemView.NoEditTriggers)
            w.setSelectionBehavior(QAbstractItemView.SelectRows)
            w.setSelectionMode(QAbstractItemView.SingleSelection)
            w.verticalHeader().hide()
            w.setAlternatingRowColors(True)
        for buton in self.u.findChildren(QPushButton):
            buton.setCursor(Qt.PointingHandCursor)
        for isim in ("bosMesaj", "saatYok", "sepetBos"):
            etiket = getattr(self.u, isim, None)
            if etiket:
                etiket.setAlignment(Qt.AlignCenter)
                etiket.setWordWrap(True)
        self.u.show()

    def bagla(self, sinyal, metot):
        # Qt'nin ürettiği ek parametreleri atla. Kullanıcı hatalarını tek yerde göster.
        def calistir(*args):
            try:
                metot()
            except ValueError as hata:
                QMessageBox.warning(self.u, "Kontrol edin", str(hata))

        sinyal.connect(calistir)

    def api(self, islem, **veri):
        try:
            cevap = self.oturum.post(ADRES + islem, json=veri, timeout=10)
            sonuc = cevap.json()
        except requests.RequestException:
            raise ValueError("Servis yanıt vermedi. İlk pencerenin açık olduğunu kontrol edin.")
        if not cevap.ok:
            raise ValueError(sonuc.get("error", "İşlem başarısız."))
        return sonuc

    def kayit(self):
        u = self.u
        if u.secret.text() != u.repeat.text():
            raise ValueError("Parolalar eşleşmiyor.")
        self.api(
            "register",
            first=u.first.text(),
            last=u.last.text(),
            phone=u.mobile.text(),
            password=u.secret.text(),
        )
        u.girisTabs.setCurrentIndex(0)
        u.phone.setText(u.mobile.text())
        for w in [u.secret, u.repeat, u.mobile, u.first, u.last]:
            w.clear()
        QMessageBox.information(u, "Kayıt tamamlandı", "Parolanızla giriş yapabilirsiniz.")

    def giris(self):
        u = self.u
        kisi = self.api("login", phone=u.phone.text(), password=u.password.text())
        yonetici = kisi["role"] == "admin"
        self.form("yonetici" if yonetici else "musteri")
        u.close()
        self.u.account.setText(kisi["first"] + ("   •   Yönetici" if yonetici else "   •   Müşteri"))
        self.bagla(self.u.logout.clicked, self.cikis)
        if yonetici:
            self.yonetici()
        else:
            self.musteri()

    def cikis(self):
        try:
            self.api("logout")
        finally:
            self.oturum.cookies.clear()
            eski = self.u
            self.giris_ekrani()
            eski.close()

    # Müşteri
    def musteri(self):
        u = self.u
        u.bookDate.setMinimumDate(QDate.currentDate())
        u.note.setMaxLength(250)
        u.services.setSelectionMode(QAbstractItemView.MultiSelection)
        u.services.setSpacing(3)
        u.slots.setViewMode(QListView.IconMode)
        u.slots.setMovement(QListView.Static)
        u.slots.setResizeMode(QListView.Adjust)
        u.slots.setSpacing(4)
        u.slots.setUniformItemSizes(True)
        u.slots.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.bagla(u.ara.textChanged, self.ara)
        self.bagla(u.rBugun.clicked, lambda: u.bookDate.setDate(QDate.currentDate()))
        self.bagla(u.rYarin.clicked, lambda: u.bookDate.setDate(QDate.currentDate().addDays(1)))
        self.bagla(u.services.itemSelectionChanged, self.personel_sec)
        self.bagla(u.staff.currentIndexChanged, self.saatler)
        self.bagla(u.bookDate.dateChanged, self.saatler)
        self.bagla(u.slots.currentRowChanged, self.ozet)
        self.bagla(u.bookSave.clicked, self.randevu_al)
        self.bagla(u.bookRefresh.clicked, self.hizmetler)
        self.bagla(u.ilkGun.clicked, self.ilk_bos_gun)
        self.bagla(u.mineRefresh.clicked, self.gecmis)
        self.bagla(u.iptal.clicked, self.iptal)
        self.bagla(
            u.nextTable.currentCellChanged, lambda: u.iptal.setEnabled(u.nextTable.currentRow() >= 0)
        )
        self.bagla(
            u.tabs.currentChanged, lambda: self.gecmis() if u.tabs.currentIndex() else self.hizmetler()
        )
        self.hizmetler()

    def ara(self):
        u = self.u
        metin = u.ara.text().strip().casefold()
        for i in range(u.services.count()):
            satir = u.services.item(i)
            satir.setHidden(metin not in satir.text().casefold())

    def secim_no(self):
        liste = self.u.services
        return [
            liste.item(i).data(Qt.UserRole) for i in range(liste.count()) if liste.item(i).isSelected()
        ]

    def hizmetler(self):
        self.katalog = self.api("catalog")
        liste = self.u.services
        onceki = self.secim_no()
        liste.blockSignals(True)
        liste.clear()
        for h in self.katalog["services"]:
            satir = QListWidgetItem(
                f"{h['name']}     ·     {h['duration']} dk     ·     {tl(h['price'])}", liste
            )
            satir.setData(Qt.UserRole, h["id"])
            satir.setSelected(h["id"] in onceki)
        liste.blockSignals(False)
        self.ara()
        self.personel_sec()

    def personel_sec(self):
        u = self.u
        secim = set(self.secim_no())
        adlar = [h["name"] for h in self.katalog["services"] if h["id"] in secim]
        u.label15.setText("  +  ".join(adlar) if adlar else "Birden fazla hizmet seçebilirsin.")
        u.label15.setWordWrap(True)
        eski = u.staff.currentData()
        u.staff.blockSignals(True)
        u.staff.clear()
        u.staff.setPlaceholderText("Önce hizmet seç" if not secim else "Uygun çalışan yok")
        for p in self.katalog["staff"]:
            if secim and secim.issubset(p["skills"]):
                u.staff.addItem(p["first"] + " " + p["last"], p["id"])
        u.staff.setCurrentIndex(max(0, u.staff.findData(eski)))
        u.staff.setEnabled(u.staff.count() > 0)
        u.staff.blockSignals(False)
        self.saatler()

    def ilk_bos_gun(self):
        sonuc = self.api("next_day", **self.secim)
        self.u.bookDate.setDate(QDate.fromString(sonuc["day"], Qt.ISODate))

    def saatler(self):
        u = self.u
        u.bosSaat.setText("Uygun saatler")
        u.ilkGun.hide()
        u.saatYok.show()
        u.slots.hide()
        u.saatYok.setText(
            "Hizmet seçince uygun saatler burada görünür."
            if not self.secim_no()
            else "Bu hizmetlerin hepsini sunan bir çalışan yok. Seçimini değiştir."
        )
        u.slots.clear()
        u.bookSave.setText("Randevu al")
        u.bookSave.setEnabled(False)
        u.summary.setText("Hizmet seçin." if not self.secim_no() else "Tümünü yapan personel yok.")
        if not u.staff.currentData():
            return
        self.secim = dict(day=tarih(u.bookDate), staff=u.staff.currentData(), services=self.secim_no())
        self.teklif = self.api("slots", **self.secim)
        for t in self.teklif["times"]:
            oge = QListWidgetItem(saat(t), u.slots)
            oge.setSizeHint(QSize(78, 40))
            oge.setTextAlignment(Qt.AlignCenter)
        if u.slots.count():
            u.saatYok.hide()
            u.slots.show()
            u.slots.setCurrentRow(0)
        else:
            u.ilkGun.show()
            u.saatYok.setText("Bu gün için boş saat yok. Başka bir gün veya çalışan seç.")
            u.summary.setText(f"{self.teklif['duration']} dk   ·   {tl(self.teklif['price'])}")

    def ozet(self):
        u = self.u
        if not u.slots.currentItem():
            return
        bas = self.teklif["times"][u.slots.currentRow()]
        sure = self.teklif["duration"]
        u.summary.setText(
            f"{u.staff.currentText()}    ·    {u.bookDate.text()}    ·    {saat(bas)} – {saat(bas+sure)}    ·    {sure} dk"
        )
        u.bookSave.setText("Randevu al   ·   " + tl(self.teklif["price"]))
        u.bookSave.setEnabled(True)

    def randevu_al(self):
        """Önizlemedeki ücret ve süre değişmişse sunucu kaydı reddeder."""
        u = self.u
        try:
            self.api(
                "book",
                **self.secim,
                start=self.teklif["times"][u.slots.currentRow()],
                note=u.note.text(),
                price=self.teklif["price"],
                duration=self.teklif["duration"],
            )
            u.note.clear()
            u.ara.clear()
            u.services.clearSelection()
            u.tabs.setCurrentIndex(1)
        finally:
            self.hizmetler()

    def gecmis(self):
        kayit = self.api("mine")
        an = now()
        self.yakin = [
            r
            for r in kayit
            if r["status"] == "Planlandı"
            and (r["day"], r["end"]) > (str(an.date()), an.hour * 60 + an.minute)
        ]
        self.u.nextTable.setCurrentCell(-1, -1)
        self.u.iptal.setEnabled(False)
        randevular(self.u.nextTable, self.yakin)
        randevular(self.u.past, [r for r in reversed(kayit) if r not in self.yakin])

    def iptal(self):
        i = self.u.nextTable.currentRow()
        if i < 0:
            raise ValueError("Üst tablodan randevu seçin.")
        if (
            QMessageBox.question(self.u, "İptal", "Seçtiğiniz randevu iptal edilsin mi?")
            == QMessageBox.Yes
        ):
            self.api("cancel", id=self.yakin[i]["id"])
            self.gecmis()

    # Yönetici
    def yonetici(self):
        u = self.u
        self.sepet = {}
        self.token = uuid4().hex
        self.gun = None
        u.begin.setDate(u.finish.date().addDays(-6))
        self.yontem = QButtonGroup(u)
        for buton in [u.nakitBtn, u.kartBtn, u.havaleBtn]:
            self.yontem.addButton(buton)
        u.nakitBtn.setChecked(True)
        u.product.setSpacing(4)
        u.product.setSelectionMode(QAbstractItemView.NoSelection)
        u.grid.hide()
        self.grafik = None
        u.status.addItems(["Tümü", *RENK])
        u.weekday.addItems("Pazartesi Salı Çarşamba Perşembe Cuma Cumartesi Pazar".split())
        u.duration.setRange(1, 720)
        u.amount.setMinimum(1)
        u.leaveStart.setTime(QTime(9, 0))
        u.leaveEnd.setTime(QTime(19, 0))
        u.grid.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.bagla(u.aBugun.clicked, lambda: u.agendaDate.setDate(QDate.currentDate()))
        self.bagla(u.aYarin.clicked, lambda: u.agendaDate.setDate(QDate.currentDate().addDays(1)))
        self.bagla(u.gorunum.clicked, self.gorunum)
        self.bagla(u.bekleyen.clicked, self.bekleyen_ac)
        self.bagla(u.sonraki.clicked, self.sonraki_gun)
        self.bagla(u.gecmisAc.clicked, self.fis_gecmisi)
        self.bagla(u.ayar.currentChanged, self.salon)
        self.bagla(u.tabs.currentChanged, self.sayfa)
        self.bagla(u.dashboardRefresh.clicked, self.rapor)
        self.bagla(u.agendaRefresh.clicked, self.takvim)
        self.bagla(u.agendaDate.dateChanged, self.takvim)
        self.bagla(u.staff.currentIndexChanged, self.ciz)
        self.bagla(u.status.currentIndexChanged, self.ciz)
        self.bagla(u.records.currentCellChanged, self.detay)
        self.bagla(u.grid.cellClicked, self.blok)
        self.bagla(u.done.clicked, lambda: self.durum("Tamamlandı"))
        self.bagla(u.absent.clicked, lambda: self.durum("Gelmedi"))
        self.bagla(u.cancel.clicked, lambda: self.durum("İptal edildi"))
        self.bagla(u.product.itemClicked, self.ekle)
        self.bagla(u.tam.clicked, lambda: u.received.setValue(self.tutar / 100))
        self.bagla(u.cikar.clicked, self.cikar)
        self.bagla(u.pay.clicked, self.odeme)
        self.bagla(u.clearCart.clicked, self.temizle)
        self.bagla(u.pending.currentIndexChanged, self.toplam)
        self.bagla(self.yontem.buttonClicked, self.toplam)
        self.bagla(u.received.valueChanged, self.toplam)
        self.bagla(u.servicesTable.cellClicked, lambda: self.duzenle(u.servicesTable.currentRow()))
        self.bagla(u.productsTable.cellClicked, lambda: self.duzenle(u.productsTable.currentRow()))
        for buton in (u.servicesNew, u.productsNew):
            self.bagla(buton.clicked, self.duzenle)
        for buton in (u.servicesSave, u.productsSave):
            self.bagla(buton.clicked, self.kaydet)
        self.bagla(u.receive.clicked, self.stok)
        self.bagla(u.people.itemClicked, lambda: self.calisan(u.people.currentRow()))
        self.bagla(u.staffNew.clicked, self.calisan)
        self.bagla(u.staffSave.clicked, self.personel_kaydet)
        self.bagla(u.weekday.currentIndexChanged, self.mesai)
        self.bagla(u.staffAdd.clicked, self.izin_ekle)
        self.bagla(u.staffRemove.clicked, self.izin_sil)
        self.takvim()

    def sayfa(self):
        u = self.u
        if u.tabs.currentWidget() == u.Agenda:
            self.takvim()
        elif u.tabs.currentWidget() == u.kasa:
            self.kasa()
        elif u.tabs.currentWidget() == u.Dashboard:
            self.rapor()
        else:
            self.salon()

    def salon(self):
        if self.u.ayar.currentWidget() == self.u.Staff:
            self.ekip()
        else:
            self.liste()

    def rapor(self):
        if self.grafik is None:
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg

            self.grafik = Figure(figsize=(8, 2.3), tight_layout=True)
            QVBoxLayout(self.u.charts).addWidget(FigureCanvasQTAgg(self.grafik))
        u = self.u
        veri = self.api("report", begin=tarih(u.begin), finish=tarih(u.finish))
        r = veri["report"]
        self.fisler(veri["payments"])
        u.totals.setText(
            f"Tamamlanan hizmetler    {tl(r['service_total'])}      /      Ürün satışı    {tl(r['product_total'])}      /      Bugün    {len(veri['today'])} randevu"
        )
        dagilim = "    •    ".join(x["method"] + " " + tl(x["amount"]) for x in r["payments"])
        u.kasaOzet.setText(
            "Dönem tahsilatı    " + tl(sum(x["amount"] for x in r["payments"])) + "      " + dagilim
        )
        self.grafik.clear()
        for ax, key, baslik in zip(
            self.grafik.subplots(1, 3),
            ["services", "counts", "products"],
            ["Hizmet (TL)", "En sık 5 işlem", "Ürün (TL)"],
        ):
            ax.set_title(baslik, fontsize=10)
            ax.tick_params(labelsize=8)
            ax.spines[["top", "right"]].set_visible(False)
            rows = r[key]
            if not rows:
                ax.text(0.5, 0.5, "Henüz kayıt yok", ha="center", color="#58776f")
                ax.set_xticks([])
                ax.set_yticks([])
            elif key == "counts":
                rows = rows[:5][::-1]
                ax.barh([x["name"][:20] for x in rows], [x["qty"] for x in rows], color="#ba7835")
                ax.xaxis.get_major_locator().set_params(integer=True)
            else:
                ax.bar(range(len(rows)), [x["total"] / 100 for x in rows], color="#1c7465")
                ticks = list(range(0, len(rows), max(1, (len(rows) + 3) // 4)))
                ax.set_xticks(ticks, [rows[i]["day"][5:] for i in ticks], rotation=25)
        self.grafik.canvas.draw()

    def takvim(self):
        u = self.u
        ozet = self.api("calendar", day=tarih(u.agendaDate))
        self.personeller = ozet["staff"]
        u.bekleyen.setText(f"Ödeme bekleyenler  ({ozet['adet']})")
        u.bekleyen.setVisible(ozet["adet"] > 0)
        sirada = ozet["sonraki"]
        u.sonraki.setVisible(bool(sirada))
        if sirada:
            self.sonraki = QDate.fromString(sirada["day"], Qt.ISODate)
            gun = QLocale().toString(self.sonraki, "d MMMM dddd")
            u.sonraki.setText(f"Sıradaki randevuya git    ·    {gun}    {saat(sirada['start'])}")
        self.gunluk = ozet["bookings"]
        eski = u.staff.currentData()
        u.staff.blockSignals(True)
        u.staff.clear()
        u.staff.addItem("Tüm çalışanlar", None)
        for p in self.personeller:
            u.staff.addItem(p["first"] + " " + p["last"], p["id"])
        u.staff.setCurrentIndex(max(0, u.staff.findData(eski)))
        u.staff.blockSignals(False)
        self.ciz()

    def sonraki_gun(self):
        self.u.staff.setCurrentIndex(0)
        self.u.status.setCurrentIndex(0)
        self.u.agendaDate.setDate(self.sonraki)

    def bekleyen_ac(self):
        self.u.tabs.setCurrentWidget(self.u.kasa)
        if self.u.pending.count() == 2:
            self.u.pending.setCurrentIndex(1)
        elif self.u.pending.count() > 2:
            self.u.pending.showPopup()

    def gorunum(self):
        u = self.u
        takvim = u.grid.isHidden()
        u.grid.setVisible(takvim)
        u.records.setVisible(not takvim and bool(self.filtre))
        u.bosGun.setVisible(not takvim and not self.filtre)
        u.gorunum.setText("Listeyi aç" if takvim else "Takvimi aç")
        self.detay()

    def ciz(self):
        u = self.u
        kisiler = [p for p in self.personeller if u.staff.currentData() in (None, p["id"])]
        ids = [p["id"] for p in kisiler]
        self.filtre = [
            r
            for r in self.gunluk
            if r["staff"] in ids
            and (u.status.currentIndex() == 0 or r["status"] == u.status.currentText())
        ]
        u.baslikGun.setText(
            f"{QLocale().toString(u.agendaDate.date(),'d MMMM dddd')}   ·   {len(self.filtre)} randevu"
        )
        u.records.setVisible(u.grid.isHidden() and bool(self.filtre))
        u.bosGun.setVisible(u.grid.isHidden() and not self.filtre)
        u.bosMesaj.setText(
            "Bu filtrelere uyan randevu yok." if self.gunluk else "Bu gün için randevu yok."
        )
        u.islem.setVisible(bool(self.filtre))
        g = u.grid
        g.clearSpans()
        g.clear()
        g.setColumnCount(len(ids))
        g.setHorizontalHeaderLabels([p["first"] + " " + p["last"] for p in kisiler])
        g.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        g.verticalHeader().show()
        bas = min([540] + [r["start"] for r in self.filtre])
        son = max([1140] + [r["end"] for r in self.filtre])
        etiketler = [saat(t) for t in range(bas, son, 15)]
        g.setRowCount(len(etiketler))
        g.setVerticalHeaderLabels(etiketler)
        g.verticalHeader().setDefaultSectionSize(32)
        self.bloklar = {}
        for i, r in enumerate(self.filtre):
            if r["status"] in ("İptal edildi", "Gelmedi"):
                continue
            satir = (r["start"] - bas) // 15
            sutun = ids.index(r["staff"])
            uzunluk = (r["end"] - r["start"] + 14) // 15
            if uzunluk > 1:
                g.setSpan(satir, sutun, uzunluk, 1)
            hucre = QTableWidgetItem(
                saat(r["start"]) + "–" + saat(r["end"]) + "  " + r["client"] + " • " + r["status"]
            )
            hucre.setBackground(QColor(RENK[r["status"]]))
            hucre.setData(Qt.UserRole, i)
            g.setItem(satir, sutun, hucre)
            self.bloklar[i] = hucre
        u.records.setCurrentCell(-1, -1)
        randevular(u.records, self.filtre)
        if self.filtre:
            ilk = next((i for i, r in enumerate(self.filtre) if r["status"] == "Planlandı"), 0)
            u.records.selectRow(ilk)
        self.detay()

    def blok(self):
        item = self.u.grid.currentItem()
        if item:
            self.u.records.selectRow(item.data(Qt.UserRole))

    def detay(self):
        u = self.u
        i = u.records.currentRow()
        r = self.filtre[i] if 0 <= i < len(self.filtre) else None
        if i in self.bloklar:
            u.grid.scrollToItem(self.bloklar[i], QAbstractItemView.PositionAtCenter)
        u.info.setText(
            f"{saat(r['start'])}   {r['client']}   ·   {r['names']}   ·   {tl(r['price'])}"
            if r
            else "Bu seçimde randevu yok."
        )
        plan = bool(r and r["status"] == "Planlandı")
        an = now()
        basladi = plan and (r["day"], r["start"]) <= (str(an.date()), an.hour * 60 + an.minute)
        u.cancel.setEnabled(plan)
        u.absent.setEnabled(basladi)
        bekliyor = bool(r and r["payment"] == "Bekliyor")
        u.done.setEnabled(basladi or bekliyor)
        u.done.setText("Ödeme al" if bekliyor else "Tamamla ve ödeme al")
        u.bilgi.setText(
            (r["note"] or ("Henüz başlamadı" if plan and not basladi else r["status"])) if r else ""
        )
        u.bilgi.setVisible(bool(r))
        u.bilgi.setWordWrap(True)

    def durum(self, durum):
        r = self.filtre[self.u.records.currentRow()]
        if r["payment"] == "Bekliyor":
            self.kasaya_git(r["id"])
            return
        if (
            QMessageBox.question(self.u, "Onay", f"{r['client']} • {durum} olarak kaydedilsin mi?")
            == QMessageBox.Yes
        ):
            self.api("status", id=r["id"], status=durum)
            self.takvim()
            if durum == "Tamamlandı":
                self.kasaya_git(r["id"])

    def kasaya_git(self, no):
        self.u.tabs.setCurrentWidget(self.u.kasa)
        index = self.u.pending.findData(no)
        if index < 0:
            raise ValueError("Ödeme listesi değişti. Lütfen tekrar kontrol edin.")
        self.u.pending.setCurrentIndex(index)

    # Kasa
    def kasa(self):
        u = self.u
        veri = self.api("inventory")
        self.bekleyen = {r["id"]: r for r in veri["pending"]}
        eski = u.pending.currentData()
        u.pending.blockSignals(True)
        u.pending.clear()
        u.pending.addItem("Sadece ürün satışı", None)
        for r in veri["pending"]:
            u.pending.addItem(f"#{r['id']}   {r['day']}   {r['client']}   /   {tl(r['price'])}", r["id"])
        u.pending.setCurrentIndex(max(0, u.pending.findData(eski)))
        u.pending.blockSignals(False)
        u.product.clear()
        for r in veri["products"]:
            if r["active"]:
                satir = QListWidgetItem(
                    f"+    {r['name']}      ·      {tl(r['price'])}      ·      {r['stock']} adet",
                    u.product,
                )
                satir.setData(Qt.UserRole, r)
                if not r["stock"]:
                    satir.setFlags(Qt.NoItemFlags)
        u.received.setValue(0)
        self.toplam()

    def fis_gecmisi(self):
        self.u.finish.setDate(QDate.currentDate())
        self.u.begin.setDate(QDate.currentDate().addDays(-6))
        self.u.tabs.setCurrentWidget(self.u.Dashboard)

    def fisler(self, kayitlar):
        u = self.u
        tablo(
            u.payments,
            ["Fiş", "Tarih", "Randevu", "Ürün satışı", "Yöntem", "Tutar", "Alınan", "Para üstü"],
            [
                [
                    r["id"],
                    r["stamp"][:16].replace("T", " "),
                    r["booking"] or "—",
                    r["sale"] or "—",
                    r["method"],
                    tl(r["total"]),
                    tl(r["received"]),
                    tl(r["received"] - r["total"]),
                ]
                for r in kayitlar
            ],
        )

    def ekle(self):
        u = self.u
        satir = u.product.currentItem()
        urun = satir.data(Qt.UserRole) if satir else None
        if not urun:
            return
        i = urun["id"]
        adet = self.sepet.get(i, {}).get("adet", 0) + 1
        if adet > urun["stock"]:
            raise ValueError("Stok yetersiz.")
        self.sepet[i] = dict(urun, adet=adet)
        self.toplam()

    def cikar(self):
        i = self.u.cart.currentRow()
        if i >= 0:
            key = list(self.sepet)[i]
            self.sepet[key]["adet"] -= 1
            if self.sepet[key]["adet"] == 0:
                del self.sepet[key]
        self.toplam()

    def toplam(self):
        """Kasa önizlemesi. Kesin tutarı sunucu tekrar hesaplar."""
        u = self.u
        r = self.bekleyen.get(u.pending.currentData())
        u.serviceInfo.setText(r["names"] if r else "Hizmet seçilmedi")
        u.serviceInfo.setWordWrap(True)
        self.tutar = r["price"] if r else 0
        secili = u.cart.currentRow()
        u.cart.clear()
        for x in self.sepet.values():
            ara = x["adet"] * x["price"]
            self.tutar += ara
            u.cart.addItem(f"{x['adet']} × {x['name']}    {tl(ara)}")
        if self.sepet:
            u.cart.setCurrentRow(secili if 0 <= secili < len(self.sepet) else len(self.sepet) - 1)
        u.cart.setVisible(bool(self.sepet))
        u.sepetBos.setVisible(not self.sepet)
        u.cikar.setEnabled(bool(self.sepet))
        u.total.setText("Toplam    " + tl(self.tutar))
        nakit = self.yontem.checkedButton().text() == "Nakit"
        for w in (u.received, u.nakit, u.tam, u.change):
            w.setVisible(nakit)
        fark = round(u.received.value() * 100) - self.tutar
        yazi = "Para üstü    " + tl(fark) if fark >= 0 else "Eksik    " + tl(-fark)
        u.change.setText(yazi)
        u.pay.setText("Ödeme al   ·   " + tl(self.tutar))
        u.pay.setEnabled(bool(r or self.sepet) and (not nakit or fark >= 0))

    def temizle(self):
        self.u.pending.setCurrentIndex(0)
        self.u.nakitBtn.setChecked(True)
        self.sepet.clear()
        self.token = uuid4().hex
        self.kasa()

    def odeme(self):
        u = self.u
        if (
            QMessageBox.question(
                u,
                "Ödeme onayı",
                f"{tl(self.tutar)} • {self.yontem.checkedButton().text()} tahsil edildi mi?",
            )
            != QMessageBox.Yes
        ):
            return
        kalemler = [[i, x["adet"], x["price"]] for i, x in self.sepet.items()]
        fis = self.api(
            "pay",
            booking=u.pending.currentData(),
            cart=kalemler,
            method=self.yontem.checkedButton().text(),
            total=self.tutar,
            received=round(u.received.value() * 100),
            token=self.token,
        )
        self.temizle()
        QMessageBox.information(
            u, "Ödendi", f"Fiş #{fis['id']}   •   {tl(fis['total'])}\nPara üstü    {tl(fis['change'])}"
        )

    # Ürün ve hizmetler aynı düzenleme adımlarını kullanır.
    def liste(self):
        u = self.u
        self.urun = u.ayar.currentWidget() == u.Products
        if self.urun:
            veri = self.api("inventory")
            self.satirlar = veri["products"]
            self.alanlar = (
                u.productsTable,
                u.productsName,
                u.productsPrice,
                u.threshold,
                u.productsActive,
            )
            az = [r["name"] for r in self.satirlar if r["active"] and r["stock"] <= r["threshold"]]
            u.alert.setText("Düşük stok • " + ", ".join(az) if az else "Stoklar yeterli")
            tablo(
                u.history,
                ["Satış", "Tarih", "Ürün", "Adet", "Birim", "Tutar"],
                [
                    [
                        r["sale"],
                        r["stamp"][:16].replace("T", " "),
                        r["name"],
                        r["qty"],
                        tl(r["price"]),
                        tl(r["price"] * r["qty"]),
                    ]
                    for r in veri["history"]
                ],
            )
        else:
            self.satirlar = self.api("catalog")["services"]
            self.alanlar = (
                u.servicesTable,
                u.servicesName,
                u.servicesPrice,
                u.duration,
                u.servicesActive,
            )
        tablo(
            self.alanlar[0],
            ["Ad", "Fiyat", "Stok / sınır" if self.urun else "Süre", "Durum"],
            [
                [
                    r["name"],
                    tl(r["price"]),
                    f"{r['stock']} / {r['threshold']}" if self.urun else str(r["duration"]) + " dk",
                    "Aktif" if r["active"] else "Pasif",
                ]
                for r in self.satirlar
            ],
        )
        self.duzenle()

    def duzenle(self, i=-1):
        w, ad, fiyat, ek, aktif = self.alanlar
        r = self.satirlar[i] if i >= 0 else {}
        self.no = r.get("id")
        if i < 0:
            w.clearSelection()
        ad.setText(r.get("name", ""))
        fiyat.setValue(r.get("price", 0) / 100)
        ek.setValue(r.get("threshold", 5) if self.urun else r.get("duration", 30))
        aktif.setChecked(bool(r.get("active", 1)))

    def kaydet(self):
        w, ad, fiyat, ek, aktif = self.alanlar
        veri = dict(
            id=self.no, name=ad.text(), price=round(fiyat.value() * 100), active=int(aktif.isChecked())
        )
        if self.urun:
            self.api("product", threshold=ek.value(), **veri)
        else:
            self.api("service", duration=ek.value(), **veri)
        self.liste()

    def stok(self):
        if not self.no:
            raise ValueError("Tablodan ürün seçin.")
        self.api("receive", id=self.no, qty=self.u.amount.value())
        self.liste()

    # Personel, mesai ve izin
    def ekip(self):
        self.veri = self.api("catalog")
        self.u.people.clear()
        for r in self.veri["staff"]:
            self.u.people.addItem(r["first"] + " " + r["last"] + ("" if r["active"] else " • Pasif"))
        self.calisan(0)

    def calisan(self, i=-1):
        u = self.u
        u.people.setCurrentRow(i)
        r = self.veri["staff"][i] if i >= 0 else {}
        self.personel_no = r.get("id")
        u.staffFirst.setText(r.get("first", ""))
        u.staffLast.setText(r.get("last", ""))
        u.staffActive.setChecked(bool(r.get("active", 1)))
        u.skills.clear()
        for h in self.veri["services"]:
            kutucuk(u.skills, h, h["id"] in r.get("skills", []), "" if h["active"] else " • Pasif")
        self.hafta = dict(r.get("week", {str(k): [540, 1140, 720, 780] for k in range(6)}))
        self.izinler = list(r.get("leaves", []))
        self.izin_listele()
        self.gun = None
        self.saat_kutulari = [u.start, u.end, u.pause, u.resume]
        self.mesai()

    def hatirla(self):
        if self.gun is None:
            return
        if self.u.works.isChecked():
            self.hafta[self.gun] = [dakika(k) for k in self.saat_kutulari]
        else:
            self.hafta.pop(self.gun, None)

    def mesai(self):
        self.hatirla()
        self.gun = str(self.u.weekday.currentIndex())
        self.u.works.setChecked(self.gun in self.hafta)
        for k, m in zip(self.saat_kutulari, self.hafta.get(self.gun, [540, 1140, 720, 780])):
            k.setTime(QTime(m // 60, m % 60))

    def izin_listele(self):
        self.u.leaves.clear()
        for d, a, b in self.izinler:
            self.u.leaves.addItem(f"{d}   {saat(a)} – {saat(b)}")

    def izin_ekle(self):
        u = self.u
        a, b = dakika(u.leaveStart), dakika(u.leaveEnd)
        if a >= b:
            raise ValueError("İzin bitişi başlangıçtan sonra olmalı.")
        self.izinler.append([tarih(u.staffDate), a, b])
        self.izin_listele()

    def izin_sil(self):
        i = self.u.leaves.currentRow()
        if i >= 0:
            self.izinler.pop(i)
        self.izin_listele()

    def personel_kaydet(self):
        u = self.u
        self.hatirla()
        cevap = self.api(
            "staff",
            id=self.personel_no,
            first=u.staffFirst.text(),
            last=u.staffLast.text(),
            active=int(u.staffActive.isChecked()),
            skills=secilenler(u.skills),
            week=self.hafta,
            leaves=self.izinler,
        )
        self.ekip()
        for i, p in enumerate(self.veri["staff"]):
            if p["id"] == cevap["id"]:
                self.calisan(i)
        QMessageBox.information(u, "Personel", "Değişiklikler kaydedildi.")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    QLocale.setDefault(QLocale(QLocale.Turkish, QLocale.Turkey))
    app.setStyleSheet((UI / "stil.qss").read_text(encoding="utf8"))
    if "--ikinci" not in sys.argv:
        sunucu = make_server("127.0.0.1", 5061, create_app(), threaded=True)
        Thread(target=sunucu.serve_forever, daemon=True).start()
    pencere = Pencere()
    sys.exit(app.exec_())
