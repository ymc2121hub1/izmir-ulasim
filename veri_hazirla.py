"""
İzmir Ulaşım - veri hazırlama
GTFS dosyalarını (ESHOT otobüs, Metro, İZBAN, Tramvay) okuyup uygulamanın
kullandığı tek bir veri.js dosyası üretir.

Kullanım (proje klasöründe):
    python veri_hazirla.py
Varsayılan olarak ../data klasörünü okur ve bu dosyanın yanına veri.js yazar.
Başka bir data klasörü için:  python veri_hazirla.py "C:/yol/data"
"""
import csv, io, json, os, sys, zipfile
from collections import defaultdict, Counter

BURASI = os.path.dirname(os.path.abspath(__file__))
DATA = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BURASI, "..", "data")

# kaynak klasör, tür kodu, durak anahtarı öneki
KAYNAKLAR = [
    ("bus-eshot-gtfs", "b", ""),
    ("rail-metro-gtfs", "m", "m"),
    ("rail-izban-gtfs", "i", "i"),
    ("rail-tramizmir-gtfs", "t", "t"),
    ("ship-izdeniz-gtfs", "v", "v"),
]
RAYLI_GUN = {"WEEKDAY": "wd", "WEEKDAYS": "wd", "SATURDAY": "sa", "SUNDAY": "su",
             "DAYSOFWEEK": "wd,sa,su"}


class Kaynak:
    """GTFS klasörü ya da (açılmamış) .zip dosyası"""
    def __init__(self, data, ad):
        self.klasor = os.path.join(data, ad)
        self.zip = None
        if not os.path.isdir(self.klasor) and os.path.exists(self.klasor + ".zip"):
            self.zip = zipfile.ZipFile(self.klasor + ".zip")
            self.adlar = {os.path.basename(n): n for n in self.zip.namelist()}
    def var(self):
        return self.zip is not None or os.path.isdir(self.klasor)
    def var_mi(self, dosya):
        return dosya in self.adlar if self.zip else os.path.exists(os.path.join(self.klasor, dosya))
    def oku(self, dosya):
        if self.zip:
            with self.zip.open(self.adlar[dosya]) as f:
                yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))
        else:
            with open(os.path.join(self.klasor, dosya), encoding="utf-8-sig", newline="") as f:
                yield from csv.DictReader(f)


def dakika(s):
    h, m, sn = s.strip().split(":")
    return int(h) * 60 + int(m) + int(sn) / 60


def main():
    bitis = {}             # tür -> tarifenin geçerlilik bitişi (YYYYMMDD)
    duraklar = []          # [anahtar, ad, lat, lon, tür]
    hatlar = {}            # hatAnahtarı -> {n, l, t, c}
    desenler = []          # güzergah desenleri

    for klasor, tur, onek in KAYNAKLAR:
        K = Kaynak(DATA, klasor)
        if not K.var():
            print("Atlandı (bulunamadı):", K.klasor, "(.zip de yok)")
            continue
        print("Okunuyor:", klasor)

        for r in K.oku("stops.txt"):
            try:
                lat, lon = float(r["stop_lat"]), float(r["stop_lon"])
            except (ValueError, KeyError):
                continue
            if r.get("location_type") not in (None, "", "0"):
                continue
            duraklar.append([onek + r["stop_id"].strip(), r["stop_name"].strip(),
                             round(lat, 6), round(lon, 6), tur])

        for r in K.oku("routes.txt"):
            rid = r["route_id"].strip()
            kisa = (r.get("route_short_name") or "").strip()
            uzun = (r.get("route_long_name") or "").strip()
            if tur == "i":
                kisa = "İZBAN"
            elif tur == "t":
                kisa = "T"
            elif tur == "v":
                kisa = uzun or kisa or "Vapur"
            hatlar[tur + ":" + rid] = {"n": kisa or rid, "l": uzun, "t": tur,
                                       "c": (r.get("route_color") or "").strip()}

        # hangi servis hangi gün tipinde çalışır
        servis_gun = {}
        if K.var_mi("feed_info.txt"):
            for r in K.oku("feed_info.txt"):
                if (r.get("feed_end_date") or "").strip():
                    bitis[tur] = max(bitis.get(tur, ""), r["feed_end_date"].strip())
        if K.var_mi("calendar.txt"):
            for r in K.oku("calendar.txt"):
                if (r.get("end_date") or "").strip() and "feed_end_date" not in r:
                    bitis[tur] = max(bitis.get(tur, ""), r["end_date"].strip())
                g = []
                if any(r[x] == "1" for x in ("monday", "tuesday", "wednesday", "thursday", "friday")):
                    g.append("wd")
                if r["saturday"] == "1": g.append("sa")
                if r["sunday"] == "1": g.append("su")
                servis_gun[r["service_id"]] = g

        sefer = {}  # trip_id -> (hat, yön, servis, tabela)
        for r in K.oku("trips.txt"):
            sefer[r["trip_id"]] = (tur + ":" + r["route_id"].strip(), r.get("direction_id", "0") or "0",
                                   r["service_id"], (r.get("trip_headsign") or "").strip())

        duraklari = defaultdict(list)  # trip -> [(sıra, durak, dk)]
        for r in K.oku("stop_times.txt"):
            t = r["trip_id"]
            if t not in sefer:
                continue
            zaman = r["departure_time"] or r["arrival_time"]
            if not zaman:
                continue
            duraklari[t].append((int(r["stop_sequence"]), onek + r["stop_id"].strip(), dakika(zaman)))

        gruplar = {}
        for t, liste in duraklari.items():
            liste.sort()
            # gece yarısını geçen seferlerde saat geriye sarıyorsa (23:58 -> 00:05) düzelt
            ek, onceki = 0, None
            for n, (sira, durak, dk) in enumerate(liste):
                if onceki is not None and dk + ek < onceki - 1:
                    ek += 1440
                liste[n] = (sira, durak, dk + ek)
                onceki = dk + ek
            hat, yon, servis, tabela = sefer[t]
            anahtar = (hat, yon, tuple(x[1] for x in liste))
            g = gruplar.setdefault(anahtar, {"ofset": None, "kalkis": defaultdict(list), "tabela": Counter()})
            bas = liste[0][2]
            if g["ofset"] is None:
                g["ofset"] = [round(x[2] - bas, 1) for x in liste]
            gunler = servis_gun.get(servis) or RAYLI_GUN.get(servis, "wd,sa,su").split(",")
            for gun in gunler or ["wd", "sa", "su"]:
                g["kalkis"][gun].append(round(bas))
            if tabela:
                g["tabela"][tabela] += 1

        for (hat, yon, durak_listesi), g in gruplar.items():
            if len(durak_listesi) < 2:
                continue
            # bozuk kayıtları ele: iki durak arası 90 dk'dan uzun ya da aynı durak tekrar ediyorsa
            o = g["ofset"]
            if any(b - a > 90 or b < a for a, b in zip(o, o[1:])) or len(set(durak_listesi)) < len(durak_listesi) * 0.8:
                print("  bozuk güzergah atlandı:", hat, len(durak_listesi), "durak")
                continue
            tabela = g["tabela"].most_common(1)[0][0] if g["tabela"] else ""
            desenler.append({
                "h": hat, "y": int(yon) if str(yon).isdigit() else 0, "s": list(durak_listesi),
                "o": g["ofset"], "hs": tabela,
                "k": {gun: sorted(set(v)) for gun, v in g["kalkis"].items()},
            })

    # ---- İZDENİZ vapur tarifesi (openapi.izmir.bel.tr'den toplanmış JSON) ----
    vyol = os.path.join(DATA, "izdeniz-vapur.json")
    if os.path.exists(vyol) and not any(d[4] == "v" for d in duraklar):
        print("Okunuyor: izdeniz-vapur.json")
        with open(vyol, encoding="utf-8") as f:
            vj = json.load(f)
        ad_ = {}
        for i in vj["iskeleler"]:
            k = "v" + str(i["IskeleId"]); ad_[i["IskeleId"]] = i["Adi"]
            duraklar.append([k, i["Adi"] + " İskelesi", round(i["Enlem"], 6), round(i["Boylam"], 6), "v"])
        GUN = {1: "wd", 6: "sa", 7: "su"}
        vgrup = {}
        for gun, a, b, kalkis, varis, _ in vj["seferler"]:
            k_dk, v_dk = dakika(kalkis + ":00"), dakika(varis + ":00")
            if v_dk < k_dk: v_dk += 1440
            sure = v_dk - k_dk
            if sure <= 0 or sure > 180: continue
            g = vgrup.setdefault((a, b, round(sure)), defaultdict(set))
            g[GUN.get(gun, "wd")].add(round(k_dk))
        for (a, b, sure), kal in vgrup.items():
            hk = f"v:{a}-{b}"
            hatlar[hk] = {"n": f"{ad_[a]}-{ad_[b]}", "l": f"{ad_[a]} → {ad_[b]} vapuru", "t": "v", "c": ""}
            desenler.append({"h": hk, "y": 0, "s": [f"v{a}", f"v{b}"], "o": [0, sure], "hs": ad_[b],
                             "k": {gun: sorted(v) for gun, v in kal.items()}})
        print(f"  {len(vj['iskeleler'])} iskele, {len(vgrup)} vapur güzergahı")

    # durak listesinde yer almayan duraklara giden desenleri temizle
    var = {d[0] for d in duraklar}
    desenler = [p for p in desenler if all(s in var for s in p["s"])]

    # bus hatlarında yön adı yoksa son durağın adını yaz
    ad = {d[0]: d[1] for d in duraklar}
    for p in desenler:
        if not p["hs"]:
            p["hs"] = ad.get(p["s"][-1], "")

    import datetime
    veri = {"duraklar": duraklar, "hatlar": hatlar, "desenler": desenler,
            "bilgi": {"olusturma": datetime.date.today().isoformat(), "bitis": bitis}}
    cikti = os.path.join(BURASI, "veri.js")
    with open(cikti, "w", encoding="utf-8") as f:
        f.write("window.IZMIR_VERI=")
        json.dump(veri, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    # ---- Dolmuş / minibüs hatları (bilgi amaçlı, ayrı dosya) ----
    dyol = os.path.join(DATA, "dolmus-hatlari.json")
    if os.path.exists(dyol):
        with open(dyol, encoding="utf-8") as f:
            dj = json.load(f)
        # koordinatları küçültmek için 1e-4 derecelik tam sayı farkları olarak yaz (uygulama açarken çözer)
        for h in dj:
            for g in h["g"]:
                k = [round(x * 1e4) for x in g.pop("k")]
                g["d"] = [v if i < 2 else v - k[i - 2] for i, v in enumerate(k)]
        dcikti = os.path.join(BURASI, "dolmus.js")
        with open(dcikti, "w", encoding="utf-8") as f:
            f.write("window.IZMIR_DOLMUS=")
            json.dump(dj, f, ensure_ascii=False, separators=(",", ":"))
            f.write(";")
        print(f"Dolmuş: {len(dj)} hat -> {dcikti} ({os.path.getsize(dcikti)/1e6:.1f} MB)")

    print(f"BAŞARILI: {len(duraklar)} durak, {len(hatlar)} hat, {len(desenler)} güzergah -> {cikti}"
          f" ({os.path.getsize(cikti)/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
