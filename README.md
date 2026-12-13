# İzmir Ulaşım

İzmir toplu ulaşımı için web uygulaması (telefona yüklenebilir / PWA).

- Yakındaki duraklar ve hatlar
- ESHOT canlı otobüs: durağa yaklaşan otobüsler, haritada araç konumları
- Rota planlama: otobüs, Metro, İZBAN, tramvay ve vapur, en fazla 2 aktarma
- Dolmuş / minibüs hatları (bilgi amaçlı)

**Kullanım:** GitHub Pages adresini telefonda Chrome ile açın → menü → *Uygulamayı yükle* (veya *Ana ekrana ekle*).

## Veri kaynakları
- ESHOT, İzmir Metro, İZBAN, Tram İzmir GTFS verileri — İzmir Büyükşehir Belediyesi Açık Veri Portalı
- Canlı otobüs ve İZDENİZ vapur saatleri — openapi.izmir.bel.tr
- Dolmuş/minibüs güzergahları — minibusguzergahlari.izmir.bel.tr
- Harita © Esri

Veriyi yenilemek için `veri_hazirla.py` (GTFS dosyaları `../data` klasöründe olmalı).
