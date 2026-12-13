"""
İzmir Ulaşım - TEK TIKLA VERİ GÜNCELLEME

Ne yapar:
  1) ESHOT, Metro, İZBAN ve Tramvay tarife (GTFS) dosyalarını resmi adreslerinden indirir
     ve ..\\data klasörüne açar (eski veriler, indirme başarılı olursa değiştirilir).
  2) İZDENİZ vapur saatlerini openapi.izmir.bel.tr'den toplar   (~6-7 dakika sürer)
  3) Dolmuş/minibüs güzergah ve ücretlerini belediye sitesinden alır (~2 dakika)
  4) veri.js ve dolmus.js dosyalarını yeniden üretir
  5) Telefona kopyalanacak ..\\izmir-ulasim-telefon.zip dosyasını hazırlar

Kullanım (uygulama klasöründe):
    python guncelle.py              -> hepsini güncelle
    python guncelle.py --hizli      -> sadece tarifeleri (vapur ve dolmuş atlanır)
Ya da guncelle.bat dosyasına çift tıklayın.
"""
import io, json, math, os, re, shutil, sys, time, urllib.request, urllib.error, urllib.parse, zipfile, datetime

BURASI = os.path.dirname(os.path.abspath(__file__))
PROJE = os.path.abspath(os.path.join(BURASI, ".."))
# GitHub otomasyonunda veri klasörü depo içindedir (IZMIR_DATA ile verilir)
DATA = os.environ.get("IZMIR_DATA") or os.path.join(PROJE, "data")

GTFS = {
    "bus-eshot-gtfs": "https://www.eshot.gov.tr/gtfs/bus-eshot-gtfs.zip",
    "rail-metro-gtfs": "https://www.izmirmetro.com.tr/gtfs/rail-metro-gtfs.zip",
    "rail-izban-gtfs": "https://www.izban.com.tr/gtfs/rail-izban-gtfs.zip",
    "rail-tramizmir-gtfs": "https://www.tramizmir.com/gtfs/rail-tramizmir-gtfs.zip",
}
OPENAPI = "https://openapi.izmir.bel.tr/api/izdeniz"
DOLMUS = "https://minibusguzergahlari.izmir.bel.tr/api/minibus"
UA = {"User-Agent": "Mozilla/5.0 (IzmirUlasim veri guncelleme)"}


def al(url, zaman_asimi=60, deneme=3):
    for k in range(deneme):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=zaman_asimi) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 429 and k < deneme - 1:   # istek sınırı: bekle, tekrar dene
                time.sleep(3 * (k + 1)); continue
            raise
        except Exception:
            if k < deneme - 1:
                time.sleep(2); continue
            raise


def al_json(url):
    return json.loads(al(url).decode("utf-8-sig"))


# ---------------------------------------------------------------- 1) GTFS
def gtfs_guncelle():
    os.makedirs(DATA, exist_ok=True)
    for ad, url in GTFS.items():
        print(f"  {ad} indiriliyor…", end=" ", flush=True)
        try:
            veri = al(url, zaman_asimi=180, deneme=2)
            z = zipfile.ZipFile(io.BytesIO(veri))
            adlar = {os.path.basename(n): n for n in z.namelist()}
            if "stops.txt" not in adlar or "stop_times.txt" not in adlar:
                raise ValueError("zip içinde stops.txt / stop_times.txt yok (dosya GTFS değil)")
            gecici = os.path.join(DATA, ad + ".yeni")
            shutil.rmtree(gecici, ignore_errors=True); os.makedirs(gecici)
            for kisa, tam in adlar.items():
                if kisa.endswith(".txt"):
                    with z.open(tam) as kaynak, open(os.path.join(gecici, kisa), "wb") as hedef:
                        shutil.copyfileobj(kaynak, hedef)
            hedef_klasor = os.path.join(DATA, ad)
            shutil.rmtree(hedef_klasor, ignore_errors=True)
            os.replace(gecici, hedef_klasor)
            print(f"tamam ({len(veri) / 1e6:.1f} MB)")
        except Exception as e:
            print(f"OLMADI, eski veri kullanılacak  [{e}]")


# ---------------------------------------------------------------- 2) Vapur
def vapur_guncelle():
    try:
        iskeleler = [i for i in al_json(f"{OPENAPI}/iskeleler") if i.get("AktifMi")]
    except Exception as e:
        print(f"  iskele listesi alınamadı, eski vapur verisi kullanılacak  [{e}]"); return
    seferler, toplam, n = [], 3 * len(iskeleler) * (len(iskeleler) - 1), 0
    for gun in (1, 6, 7):                  # hafta içi, Cumartesi, Pazar
        for a in iskeleler:
            for b in iskeleler:
                if a["IskeleId"] == b["IskeleId"]:
                    continue
                n += 1
                print(f"\r  vapur saatleri: {n}/{toplam}", end="", flush=True)
                time.sleep(1.15)           # sunucu saniyede ~1 isteğe izin veriyor
                try:
                    j = al_json(f"{OPENAPI}/vapursaatleri/{a['IskeleId']}/{b['IskeleId']}/{gun}/0")
                except Exception:
                    continue
                for h in j or []:
                    for s in h.get("seferSatirlari") or []:
                        if s.get("IptalMi"):
                            continue
                        ss = s.get("seferSaatleri") or []
                        k = next((x["KalkisSaati"] for x in ss if x.get("KalkisSaati")), None)
                        v = next((x["VarisSaati"] for x in reversed(ss) if x.get("VarisSaati")), None)
                        if k and v:
                            seferler.append([gun, a["IskeleId"], b["IskeleId"], k[:5], v[:5], (s.get("Aciklama") or "").strip()])
    print()
    if len(seferler) < 100:
        print(f"  çok az sefer geldi ({len(seferler)}), eski vapur verisi korunuyor"); return
    with open(os.path.join(DATA, "izdeniz-vapur.json"), "w", encoding="utf-8") as f:
        json.dump({"kaynak": OPENAPI, "alinma": datetime.datetime.now().isoformat(timespec="minutes"),
                   "iskeleler": [{k: i[k] for k in ("IskeleId", "Adi", "Enlem", "Boylam")} for i in iskeleler],
                   "seferler": seferler}, f, ensure_ascii=False)
    print(f"  tamam: {len(iskeleler)} iskele, {len(seferler)} sefer")


# ---------------------------------------------------------------- 3) Dolmuş
def mesafe(a1, o1, a2, o2):
    r = math.pi / 180
    x = math.sin((a2 - a1) * r / 2) ** 2 + math.cos(a1 * r) * math.cos(a2 * r) * math.sin((o2 - o1) * r / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(x))


def dolmus_guncelle():
    try:
        hatlar = al_json(f"{DOLMUS}/hatlar")
    except Exception as e:
        print(f"  dolmuş hat listesi alınamadı, eski veri kullanılacak  [{e}]"); return
    cikti = []
    for n, h in enumerate(hatlar, 1):
        print(f"\r  dolmuş hatları: {n}/{len(hatlar)}", end="", flush=True)
        g_liste = []
        for z in h.get("guzergahlar") or []:
            try:
                k = json.loads(z.get("koordinatJson") or "[]")
            except Exception:
                k = []
            s, son = [], None
            for p in k:                                   # ~200 m'de bir nokta yeterli
                if son is None or mesafe(son[0], son[1], p[0], p[1]) >= 200:
                    s.append(p); son = p
            if k and son is not k[-1]:
                s.append(k[-1])
            ac = [x.strip() for x in re.split(r"\n\s*\n", z.get("aciklama") or "") if x.strip()]
            g_liste.append({"ad": (z.get("guzergahAdi") or "").strip(), "yon": z.get("yon"), "ac": (ac[-1] if ac else "")[:700],
                            "k": [round(v, 4) for p in s for v in p[:2]]})
        u = None
        try:
            uc = [x.get("ucret") for x in al_json(f"{DOLMUS}/ucretler/{urllib.parse.quote(h['hatKodu'])}") or [] if (x.get("ucret") or 0) > 0]
            u = [min(uc), max(uc)] if uc else None
        except Exception:
            pass
        cikti.append({"kod": h.get("hatKodu"), "ad": (h.get("hatAdi") or "").strip(), "ilce": h.get("ilce"), "u": u, "g": g_liste})
        time.sleep(0.15)
    print()
    if len(cikti) < 50:
        print("  çok az hat geldi, eski dolmuş verisi korunuyor"); return
    with open(os.path.join(DATA, "dolmus-hatlari.json"), "w", encoding="utf-8") as f:
        json.dump(cikti, f, ensure_ascii=False, separators=(",", ":"))
    print(f"  tamam: {len(cikti)} hat")


# ---------------------------------------------------------------- 4-5) Üret + paketle
def surum_yenile():
    # telefonlardaki uygulama yeni sürümü indirsin diye önbellek sürümünü değiştir
    sw = os.path.join(BURASI, "sw.js")
    with open(sw, encoding="utf-8") as f:
        icerik = f.read()
    icerik = re.sub(r'const SURUM = "[^"]*";', f'const SURUM = "izmir-ulasim-{datetime.datetime.now():%Y%m%d%H%M}";', icerik)
    with open(sw, "w", encoding="utf-8") as f:
        f.write(icerik)


def telefon_paketi():
    surum_yenile()
    zip_yol = os.path.join(PROJE, "izmir-ulasim-telefon.zip")
    with zipfile.ZipFile(zip_yol, "w", zipfile.ZIP_DEFLATED) as z:
        for ad in ("index.html", "veri.js", "dolmus.js", "manifest.webmanifest", "sw.js"):
            if os.path.exists(os.path.join(BURASI, ad)):
                z.write(os.path.join(BURASI, ad), ad)
        for klasor in ("lib", "ikon"):
            for kok, _, dosyalar in os.walk(os.path.join(BURASI, klasor)):
                for d in dosyalar:
                    tam = os.path.join(kok, d)
                    z.write(tam, os.path.relpath(tam, BURASI).replace("\\", "/"))
    print(f"  telefon paketi: {zip_yol} ({os.path.getsize(zip_yol) / 1e6:.1f} MB)")


def main():
    hizli = "--hizli" in sys.argv
    print("1) Tarife (GTFS) dosyaları"); gtfs_guncelle()
    if not hizli:
        print("2) Vapur saatleri"); vapur_guncelle()
        print("3) Dolmuş hatları"); dolmus_guncelle()
    eksik = [ad for ad in GTFS if not os.path.exists(os.path.join(DATA, ad, "stops.txt"))]
    if eksik:
        print(f"\nDURDURULDU: şu tarifeler yok, mevcut uygulama verisi değiştirilmedi: {', '.join(eksik)}")
        sys.exit(1)
    print("4) veri.js / dolmus.js üretiliyor")
    sys.argv = [sys.argv[0], DATA]
    sys.path.insert(0, BURASI)
    import veri_hazirla
    veri_hazirla.DATA = DATA
    veri_hazirla.main()
    if os.environ.get("IZMIR_PAKETSIZ"):
        surum_yenile()
    else:
        print("5) Telefon paketi"); telefon_paketi()
    print("\nBİTTİ." + ("" if os.environ.get("IZMIR_PAKETSIZ") else " Telefonda: izmir-ulasim-telefon.zip'i aynı klasöre ayıklayın, yerel sunucuyu başlatıp uygulamayı bir kez açın."))


if __name__ == "__main__":
    main()
