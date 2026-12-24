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
import argparse, csv, json, os, re, statistics, threading, time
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
KONUM = {"Giriş": (110, 250), "A": (450, 120), "B": (450, 380), "Çıkış": (790, 250)}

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
        self.taban_s = []            # ilk olcumlerden baslangic degeri
        self.taban_d = []
        self.durum = "yok"

    def olcum(self, s, d, p):
        self.son = time.time()
        self.sicaklik, self.duman, self.pir = s, d, p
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
                        kutu.olcum(float(alan[1]), int(alan[4]), int(alan[5]))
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


def pencere(m):
    import tkinter as tk
    kok = tk.Tk()
    kok.title("Merkezi bilgisayar - yangın yönlendirme demosu")
    ust = tk.Label(kok, font=("Segoe UI", 20, "bold"))
    ust.pack(fill="x", pady=(10, 0))
    tuval = tk.Canvas(kok, width=900, height=500, bg="white", highlightthickness=0)
    tuval.pack()
    kayit = tk.Listbox(kok, height=8, font=("Consolas", 11))
    kayit.pack(fill="x", padx=10, pady=(0, 10))

    def ciz():
        yol = m.guncelle()
        tuval.delete("all")
        yol_kenar = set(zip(yol, yol[1:])) if yol else set()
        for u, v in HARITA.edges():
            on = (u, v) in yol_kenar or (v, u) in yol_kenar
            (x1, y1), (x2, y2) = KONUM[u], KONUM[v]
            tuval.create_line(x1, y1, x2, y2, width=12 if on else 4,
                              fill="#2E7D32" if on else "#CFD8DC", capstyle="round")
        for d, (x, y) in KONUM.items():
            if d in m.kutular:
                k = m.kutular[d]
                tuval.create_oval(x - 55, y - 55, x + 55, y + 55, fill=RENK[k.durum], outline="")
                tuval.create_text(x, y - 12, text=d, fill="white", font=("Segoe UI", 26, "bold"))
                tuval.create_text(x, y + 22, text=k.durum, fill="white", font=("Segoe UI", 12, "bold"))
                bilgi = "%s" % (k.port or "bağlı değil")
                if k.sicaklik is not None and k.durum != "kayıp":
                    st = "%.1f °C" % k.sicaklik if k.sicaklik > -100 else "sıcaklık yok"
                    bilgi += "   %s   MQ-2 %d mV" % (st, k.duman)
                if k.son is not None and k.durum == "kayıp":
                    bilgi += "   son mesaj %.0f sn önce" % (time.time() - k.son)
                tuval.create_text(x, y + 75 if d == "A" else y - 75, text=bilgi, font=("Segoe UI", 12))
            else:
                tuval.create_rectangle(x - 60, y - 35, x + 60, y + 35, fill="#263238", outline="")
                tuval.create_text(x, y, text=d, fill="white", font=("Segoe UI", 18, "bold"))
        if yol:
            ust.config(text="Güvenli yol: " + " → ".join(yol), fg="#2E7D32")
        else:
            ust.config(text="Güvenli yol yok: sabit çıkış işaretlerini izleyin", fg="#C62828")
        kayit.delete(0, "end")
        for o in m.olaylar[-8:]:
            kayit.insert("end", o)
        kok.after(250, ciz)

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
