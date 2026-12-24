# -*- coding: utf-8 -*-
"""
Merkezi bilgisayar demosu (heartbeat + yeniden yonlendirme).

Her sensor kutusu USB'den yaklasik 1,5 sn'de bir olcum satiri yollar; bu satir
"buradayim" mesajidir (heartbeat). Bir kutudan ZAMAN_ASIMI sn boyunca satir
gelmezse kutu "kayip" sayilir, haritadan cikarilir ve en kisa guvenli yol
yeniden hesaplanir. Sicaklik veya duman artarsa kutu "tehlike" sayilir ve yine
o koridordan kacinilir.

Calistirma:  python merkez_demo.py
Kutulari elle eslemek icin:  python merkez_demo.py --A COM11 --B COM22
Pencere acmadan deneme:      python merkez_demo.py --test 30
"""
import argparse, collections, csv, json, os, re, statistics, threading, time
from datetime import datetime

import networkx as nx
import serial
from serial.tools import list_ports

ZAMAN_ASIMI = 4.0        # sn: bu kadar mesaj gelmezse kutu kayip
SICAK_FARK = 3.0         # C: baslangica gore bu kadar artis "sicak"
SICAK_MUTLAK = 40.0      # C: bu degerin ustu her zaman "sicak"
DUMAN_FARK = 500         # mV: MQ-2 baslangica gore bu kadar artis "duman"
KUTULAR = ["A", "B"]

# Koridor haritasi: A yolu kisa, B yolu uzun.
HARITA = nx.Graph()
HARITA.add_edge("Giriş", "A", weight=2)
HARITA.add_edge("A", "Çıkış", weight=2)
HARITA.add_edge("Giriş", "B", weight=3)
HARITA.add_edge("B", "Çıkış", weight=3)
KONUM = {"Giriş": (85, 235), "A": (380, 105), "B": (380, 365), "Çıkış": (675, 235)}
GRAFIK_SN = 120          # grafiklerde gosterilen son sure

KLASOR = os.path.dirname(os.path.abspath(__file__))
ESLEME = os.path.join(KLASOR, "kutular.json")   # kart seri no -> kutu adi
SATIR = re.compile(r"^\d+,-?\d+(\.\d+)?,-?\d+,-?\d+,-?\d+,-?\d+$")


class Kutu:
    def __init__(self, ad):
        self.ad = ad
        self.port = None
        self.son = None              # son mesajin zamani
        self.sicaklik = None
        self.duman = None
        self.pir = None
        self.hava = None             # MQ-135 (mV); bagli degilse -1
        self.gecmis = collections.deque(maxlen=400)   # (zaman, sicaklik, mq2, mq135)
        self.taban_s = []            # ilk olcumlerden baslangic degeri
        self.taban_d = []
        self.durum = "yok"

    def olcum(self, s, d, p, h=-1):
        self.son = time.time()
        self.sicaklik, self.duman, self.pir, self.hava = s, d, p, h
        self.gecmis.append((self.son, s, d, h))
        if s > -100 and len(self.taban_s) < 5:
            self.taban_s.append(s)
        if d >= 0 and len(self.taban_d) < 5:
            self.taban_d.append(d)

    def sifirla(self):
        self.taban_s, self.taban_d = [], []

    def hesapla(self, simdi):
        if self.son is None:
            return "yok"
        if simdi - self.son > ZAMAN_ASIMI:
            return "kayıp"
        if self.sicaklik is not None and self.sicaklik <= -100:
            # Daha once olcum yaptiysa sensor bozuldu; hic olcmediyse sensor takili degil.
            return "sensör arızası" if self.taban_s else "çalışıyor"
        if self.taban_s and (self.sicaklik >= SICAK_MUTLAK or
                             self.sicaklik - statistics.median(self.taban_s) >= SICAK_FARK):
            return "sıcak"
        if self.taban_d and self.duman is not None and \
                self.duman - statistics.median(self.taban_d) >= DUMAN_FARK:
            return "duman"
        return "çalışıyor"


class Merkez:
    def __init__(self, sabit):
        self.kutular = {ad: Kutu(ad) for ad in KUTULAR}
        self.sabit = sabit           # {"A": "COM11"} gibi elle esleme
        self.port_kutu = {}          # kart anahtari -> kutu adi
        if os.path.exists(ESLEME):
            self.port_kutu.update(json.load(open(ESLEME, encoding="utf-8")))
        self.acik = set()
        self.kilit = threading.Lock()
        self.olaylar = []
        self.yol = None
        self.dosya = os.path.join(KLASOR, "olaylar_%s.csv" % datetime.now().strftime("%Y%m%d_%H%M%S"))
        with open(self.dosya, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f, delimiter=";").writerow(["saat", "olay", "yol", "hesap_ms"])
        for ad, p in sabit.items():
            self.port_kutu[p.upper()] = ad
        threading.Thread(target=self.tara, daemon=True).start()

    # ---- seri portlar
    def tara(self):
        while True:
            for p in list_ports.comports():
                if "Bluetooth" in p.description or p.device in self.acik:
                    continue
                anahtar = (p.serial_number or p.device).upper()
                ad = self.port_kutu.get(p.device.upper()) or self.port_kutu.get(anahtar)
                if ad is None:
                    if self.sabit:
                        continue
                    bos = [k for k in KUTULAR if k not in self.port_kutu.values()]
                    if not bos:
                        continue
                    ad = bos[0]
                    self.port_kutu[anahtar] = ad
                    if p.serial_number:
                        kalici = {k: v for k, v in self.port_kutu.items() if not k.startswith("COM")}
                        json.dump(kalici, open(ESLEME, "w", encoding="utf-8"), indent=1)
                self.acik.add(p.device)
                threading.Thread(target=self.oku, args=(p.device, ad), daemon=True).start()
            time.sleep(1)

    def oku(self, port, ad):
        kutu = self.kutular[ad]
        try:
            s = serial.Serial(port, 115200, timeout=1)
        except Exception:
            self.acik.discard(port)
            return
        with self.kilit:
            kutu.port = port
            kutu.sifirla()
        self.olay("%s kutusu bağlandı (%s)" % (ad, port))
        try:
            while True:
                satir = s.readline().decode("utf-8", "replace").strip()
                if SATIR.match(satir):
                    alan = satir.split(",")
                    with self.kilit:
                        kutu.olcum(float(alan[1]), int(alan[4]), int(alan[5]), int(alan[3]))
        except Exception:
            pass
        finally:
            try:
                s.close()
            except Exception:
                pass
            self.acik.discard(port)

    # ---- karar
    def olay(self, metin, yol="", ms=""):
        saat = datetime.now().strftime("%H:%M:%S")
        self.olaylar.append("%s  %s" % (saat, metin))
        with open(self.dosya, "a", newline="", encoding="utf-8-sig") as f:
            csv.writer(f, delimiter=";").writerow([saat, metin, yol, ms])

    def guncelle(self):
        simdi = time.time()
        with self.kilit:
            for k in self.kutular.values():
                yeni = k.hesapla(simdi)
                if yeni != k.durum:
                    ek = ""
                    if yeni == "kayıp":
                        ek = " (son mesaj %.1f sn önce)" % (simdi - k.son)
                    if k.durum != "yok" or yeni != "yok":
                        self.olay("%s: %s → %s%s" % (k.ad, k.durum, yeni, ek))
                    k.durum = yeni
            engel = [k.ad for k in self.kutular.values() if k.durum != "çalışıyor"]
        t0 = time.perf_counter()
        g = HARITA.copy()
        g.remove_nodes_from(engel)
        try:
            yol = nx.shortest_path(g, "Giriş", "Çıkış", weight="weight")
        except nx.NetworkXNoPath:
            yol = None
        ms = (time.perf_counter() - t0) * 1000
        if yol != self.yol:
            yazi = " → ".join(yol) if yol else "YOK"
            self.olay("Yeni yol: %s" % yazi, yazi, "%.2f" % ms)
            self.yol = yol
        return yol


RENK = {"çalışıyor": "#1B8A5A", "sıcak": "#E07B00", "duman": "#E07B00",
        "kayıp": "#C62828", "sensör arızası": "#8E24AA", "yok": "#9E9E9E"}


def grafik(tv, x, y, w, h, veri, renk, baslik, birim):
    """Son GRAFIK_SN saniyenin cizgi grafigi."""
    simdi = time.time()
    noktalar = [(t, v) for t, v in veri if v is not None and simdi - t <= GRAFIK_SN]
    tv.create_rectangle(x, y, x + w, y + h, fill="#F7F9F8", outline="#DDE3E0")
    tv.create_text(x + 8, y + 6, text=baslik, anchor="nw", font=("Segoe UI", 10, "bold"), fill="#37474F")
    if len(noktalar) < 2:
        tv.create_text(x + w / 2, y + h / 2 + 6, text="veri yok", font=("Segoe UI", 10), fill="#9E9E9E")
        return
    vs = [v for _, v in noktalar]
    alt, ust = min(vs), max(vs)
    pay = max((ust - alt) * 0.15, 0.5 if birim == "°C" else 20)
    alt, ust = alt - pay, ust + pay
    gx, gy, gw, gh = x + 8, y + 24, w - 16, h - 32
    xy = []
    for t, v in noktalar:
        xy += [gx + gw * (1 - (simdi - t) / GRAFIK_SN), gy + gh * (1 - (v - alt) / (ust - alt))]
    tv.create_line(*xy, fill=renk, width=2, smooth=True)
    son = vs[-1]
    tv.create_text(x + w - 8, y + 6, anchor="ne", font=("Segoe UI", 10, "bold"), fill=renk,
                   text=("%.1f %s" % (son, birim)) if birim == "°C" else ("%d %s" % (son, birim)))


def pencere(m):
    import tkinter as tk
    kok = tk.Tk()
    kok.title("Merkezi bilgisayar - yangın yönlendirme paneli")
    kok.configure(bg="white")
    ust = tk.Label(kok, font=("Segoe UI", 20, "bold"), bg="white")
    ust.pack(fill="x", pady=(10, 4))
    orta = tk.Frame(kok, bg="white")
    orta.pack()
    tuval = tk.Canvas(orta, width=760, height=470, bg="white", highlightthickness=0)
    tuval.pack(side="left")
    panel = tk.Canvas(orta, width=560, height=470, bg="white", highlightthickness=0)
    panel.pack(side="left", padx=(10, 0))
    kayit = tk.Listbox(kok, height=7, font=("Consolas", 11))
    kayit.pack(fill="x", padx=12, pady=(6, 12))

    def harita(yol):
        tuval.delete("all")
        tuval.create_text(12, 8, text="Koridor haritası", anchor="nw", font=("Segoe UI", 13, "bold"), fill="#37474F")
        yol_kenar = set(zip(yol, yol[1:])) if yol else set()
        for u, v in HARITA.edges():
            on = (u, v) in yol_kenar or (v, u) in yol_kenar
            (x1, y1), (x2, y2) = KONUM[u], KONUM[v]
            tuval.create_line(x1, y1, x2, y2, width=12 if on else 4,
                              fill="#2E7D32" if on else "#CFD8DC", capstyle="round")
        for d, (x, y) in KONUM.items():
            if d in m.kutular:
                k = m.kutular[d]
                tuval.create_oval(x - 52, y - 52, x + 52, y + 52, fill=RENK[k.durum], outline="")
                tuval.create_text(x, y - 12, text=d, fill="white", font=("Segoe UI", 26, "bold"))
                tuval.create_text(x, y + 22, text=k.durum, fill="white", font=("Segoe UI", 11, "bold"))
            else:
                tuval.create_rectangle(x - 58, y - 32, x + 58, y + 32, fill="#263238", outline="")
                tuval.create_text(x, y, text=d, fill="white", font=("Segoe UI", 17, "bold"))
        lejant = [("çalışıyor", "çalışıyor"), ("sıcak", "sıcak / duman"), ("kayıp", "kayıp"), ("sensör arızası", "sensör arızası")]
        for i, (anahtar, ad) in enumerate(lejant):
            lx = 20 + i * 175
            tuval.create_oval(lx, 448, lx + 14, 462, fill=RENK[anahtar], outline="")
            tuval.create_text(lx + 20, 455, text=ad, anchor="w", font=("Segoe UI", 10))

    def kartlar():
        panel.delete("all")
        for i, ad in enumerate(KUTULAR):
            k = m.kutular[ad]
            y0 = i * 238
            panel.create_rectangle(0, y0, 560, y0 + 226, fill="white", outline="#DDE3E0")
            panel.create_oval(12, y0 + 10, 52, y0 + 50, fill=RENK[k.durum], outline="")
            panel.create_text(32, y0 + 30, text=ad, fill="white", font=("Segoe UI", 16, "bold"))
            panel.create_text(64, y0 + 18, text="Kutu %s · %s" % (ad, k.durum), anchor="w", font=("Segoe UI", 13, "bold"))
            if k.son is None:
                alt = "bağlı değil"
            else:
                alt = "%s · son mesaj %.1f sn önce" % (k.port or "-", time.time() - k.son)
                if k.hava is not None and k.hava >= 0:
                    alt += " · MQ-135 %d mV" % k.hava
            panel.create_text(64, y0 + 40, text=alt, anchor="w", font=("Segoe UI", 10), fill="#546E7A")
            veri = list(k.gecmis)
            grafik(panel, 10, y0 + 62, 265, 154, [(t, s if s > -100 else None) for t, s, _, _ in veri],
                   "#D84315", "Sıcaklık (son 2 dk)", "°C")
            grafik(panel, 285, y0 + 62, 265, 154, [(t, d if d >= 0 else None) for t, _, d, _ in veri],
                   "#1565C0", "MQ-2 duman (son 2 dk)", "mV")

    def ciz():
        yol = m.guncelle()
        harita(yol)
        kartlar()
        if yol:
            ust.config(text="Güvenli yol: " + " → ".join(yol), fg="#2E7D32")
        else:
            ust.config(text="Güvenli yol yok: sabit çıkış işaretlerini izleyin", fg="#C62828")
        kayit.delete(0, "end")
        for o in m.olaylar[-7:]:
            kayit.insert("end", o)
        kok.after(500, ciz)

    ciz()
    kok.mainloop()


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--A")
    a.add_argument("--B")
    a.add_argument("--test", type=int, default=0, help="pencere açmadan N saniye çalış")
    arg = a.parse_args()
    m = Merkez({k: v for k, v in (("A", arg.A), ("B", arg.B)) if v})
    if arg.test:
        for _ in range(arg.test):
            yol = m.guncelle()
            print({k: (v.durum, v.sicaklik) for k, v in m.kutular.items()}, "yol:", yol)
            time.sleep(1)
        print("\n".join(m.olaylar))
        print("kayıt dosyası:", m.dosya)
    else:
        pencere(m)
