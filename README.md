# idaabet — Değer Odaklı Maç Analiz ve Topluluk Platformu (PWA)

Mobil öncelikli (iOS Safari PWA uyumlu), harici API anahtarı gerektirmeyen değer odaklı maç analiz, 3 seviyeli kupon kurgusu, üyelik ve kupon paylaşım uygulaması.

## Öne Çıkan Özellikler
- **Resmi İddaa & Açılış Oranları:** `sportsbookv2.iddaa.com` resmi oranları + DraftKings açılış → güncel oran hareketi (`↓ Para Girişi` / `↑ Yükseliş`) + piyasa oynanma dağılımı (%).
- **2. Öncelikli Kaynak Araştırması:** Eksik veri tespit edildiğinde otomatik olarak Google Haberler TR RSS, BBC Sport RSS, ESPN Maç Özeti ve ESPN Core Odds taranır ve kaynak açıkça etiketlenir.
- **Sıfır Uydurma & 48 Saat Kuralı:** Bulunamayan veri `"Bulamadım"` olarak işaretlenir; haberler yalnızca son 48 saat içinde yayınlanmışsa kullanılır.
- **Alt Sınır Matematiği & Manuel İddaa Düzenleme:** `Alt Sınır = 100 / Olasılık (%)` + güvenlik payı (`%0 / %5 / %10`). Herhangi bir maçın oranı değiştirildiğinde karar ve 3 seviyeli kupon anında güncellenir.
- **Üyelik, Özelleştirilebilir Profil & Topluluk:** SQLite tabanlı kayıt/giriş, avatar/renk/banner teması özelleştirme, herkese açık profil (`/#/u/kullanici_adi`), Topluluk akışı ve WhatsApp uyumlu kupon paylaşımı.
- **iOS Safari PWA:** `manifest.json`, `sw.js`, Apple touch meta etiketleri ve `JSON Dışa / İçe Aktar` yedekleme.

## Render ile Canlıya Alma (Ücretsiz)
1. [render.com](https://render.com) hesabında **New → Blueprint** (veya **New → Web Service**) seç.
2. Bu GitHub reposunu (`alpericer/idaabet`) bağla (`render.yaml` otomatik algılanır).
3. **Apply / Deploy** butonuna tıkla; 1–2 dakika içinde kalıcı `https://...onrender.com` adresin hazır olur.

> **Not:** Ücretsiz Render planında SQLite veritabanı uyku/redeploy sonrası sıfırlanabilir. Kalıcı kullanıcı/kupon saklamak için ücretli planda Persistent Disk bağlayıp `DB_PATH` ortam değişkenini disk yoluna (ör. `/var/data/app.db`) ayarlayabilirsiniz.

## Yerel Çalıştırma
```bash
pip install -r requirements.txt
uvicorn webapp.app:app --host 0.0.0.0 --port 8000
```

## iOS Safari "Ana Ekrana Ekle" (PWA)
1. Canlı adresi iPhone'da **Safari** ile aç.
2. Alt çubuktaki **Paylaş** simgesine dokun.
3. **"Ana Ekrana Ekle"** seçeneğini onayla.
