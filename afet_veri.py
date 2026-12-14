"""
Deterministik başlangıç verileri: afet türleri, koli tipleri ve kaynakları.

Bu dosya simülasyondan bağımsızdır; arayüz (kolisim.py) buradaki varsayılanları
kullanıcıya düzenlenebilir girdi olarak sunar. Her varsayılanın yanında dayanağı
yazılıdır. "VARSAYIM" etiketli değerler resmi bir kaynaktan doğrudan alınmamıştır;
model kurgusu için seçilmiştir ve arayüzde değiştirilebilir.
"""

# ---------------------------------------------------------------------------
# KAYNAKLAR (APA 7, kısa anahtar -> tam künye)
# ---------------------------------------------------------------------------
KAYNAKLAR = {
    "AFAD2014": "Afet ve Acil Durum Yönetimi Başkanlığı. (2014). Açıklamalı afet yönetimi terimleri sözlüğü. AFAD.",
    "VW2006": "Van Wassenhove, L. N. (2006). Humanitarian aid logistics: Supply chain management in high gear. "
              "Journal of the Operational Research Society, 57(5), 475–489. https://doi.org/10.1057/palgrave.jors.2602125",
    "KS2009": "Kovács, G., & Spens, K. M. (2009). Identifying challenges in humanitarian logistics. International "
              "Journal of Physical Distribution & Logistics Management, 39(6), 506–528. https://doi.org/10.1108/09600030910985848",
    "BirGun2023": "BirGün. (2023, 15 Şubat). AFAD, deprem bölgeleri için “öncelikli ihtiyaç malzemeleri” listesi yayımladı. "
                  "https://www.birgun.net/haber/afad-deprem-bolgeleri-icin-oncelikli-ihtiyac-malzemeleri-listesi-yayimladi-421575",
    "EM-DAT": "CRED. (2023). EM-DAT disaster classification system. Centre for Research on the "
              "Epidemiology of Disasters, UCLouvain. https://doc.emdat.be/docs/data-structure-and-content/disaster-classification-system/",
    "IRDR": "Integrated Research on Disaster Risk. (2014). Peril classification and hazard glossary "
            "(IRDR DATA Publication No. 1). https://council.science/wp-content/uploads/2019/12/Peril-Classification-and-Hazard-Glossary-1.pdf",
    "Sphere2018": "Sphere Association. (2018). The Sphere handbook: Humanitarian charter and minimum standards "
                  "in humanitarian response (4th ed.). Practical Action Publishing. https://doi.org/10.3362/9781908176707",
    "Sphere2004": "The Sphere Project. (2004). Humanitarian charter and minimum standards in disaster response "
                  "(2nd ed.), Bölüm 4: Shelter, settlement and non-food items. The Sphere Project. [Baskı yılı doğrulanacak]",
    "SphereFriendly": "Sphere Association. (2026). The friendly Sphere handbook: Humanitarian charter and minimum "
                      "standards in disaster response (2018 Sphere El Kitabı'nın kısaltılmış sürümü). "
                      "https://sphere-standards-media.s3.eu-central-1.amazonaws.com/app/uploads/2025/12/20165032/Sphere-friendly-handbook_FINAL.pdf",
    "Sphere2011": "The Sphere Project. (2011). Humanitarian charter and minimum standards in humanitarian response "
                  "(3rd ed.). Practical Action Publishing.",
    "UNICEF": "UNICEF Supply Division. (t.y.). UNICEF's WASH and dignity kit. "
              "https://www.unicef.org/supply/unicefs-wash-and-dignity-kit",
    "IFE": "IFE Core Group. (2017). Infant and young child feeding in emergencies: Operational guidance for "
           "emergency relief staff and programme managers (Version 3.0). https://www.ennonline.net/operationalguidance-v3-2017",
    "FOG": "USAID/OFDA. (t.y.). Field operations guide for disaster assessment and response, Bölüm D: Food and "
           "nutrition (Table III-8). https://relief.unboundmedicine.com/relief/view/Field-Operations-Guide/502054/all/D__Food_and_Nutrition",
    "WFP": "World Food Programme. (t.y.). The WFP food basket. https://www.wfp.org/wfp-food-basket",
    "DREF": "IFRC. (2020). DREF guidelines. International Federation of Red Cross and Red Crescent Societies. "
            "https://www.ifrc.org/sites/default/files/2021-06/20200511_DREF_Guidelines_ONLINE-_OPT_FINAL-1.pdf",
    "TUIK-Aile": "TÜİK. (2026). İstatistiklerle Aile, 2025 [Haber bülteni]. Türkiye İstatistik Kurumu.",
    "TUIK-Dogum": "TÜİK. (2025, 13 Mayıs). Doğum İstatistikleri, 2024 [Haber bülteni]. Türkiye İstatistik Kurumu.",
}

# ---------------------------------------------------------------------------
# AFET TÜRLERİ
# Üst düzey ayrım tez kaynakçasındaki kaynaklardan gelir: AFAD (2014) afeti doğa, teknoloji
# veya insan kaynaklı olay olarak tanımlar; Van Wassenhove (2006) afetleri kaynak (doğal /
# insan kaynaklı) ve başlangıç hızı (ani / yavaş) eksenlerinde dört tipe ayırır.
# Sınıflandırma: EM-DAT (2023 sadeleştirilmiş ağaç) doğal afet alt grupları
# IRDR (2014) sınıflandırmasını izler. Yalnızca ayni yardım (koli) gerektirmesi
# beklenen ana türler alınmıştır.
#
# Destek süresi aralıkları VARSAYIMDIR: türe özgü resmi bir "destek süresi"
# istatistiği bulunamamıştır. Çerçeve olarak IFRC DREF yönergesindeki
# "yardım evresi 3–4 aydan uzun sürmemeli, istisnai durumda en fazla 6 ay"
# ifadesi (IFRC, 2020, s. 17) alınmış; üst sınırlar 180 günü aşmayacak şekilde
# ani başlangıçlı afetler için kısa, yavaş başlangıçlı afetler için uzun seçilmiştir.
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# AFET TÜRÜNE GÖRE KOLİ PROFİLİ (katsayı: 0 = gerekmez, 1 = standart)
# Gerekçe: Sphere barınma standardı 4'teki ev eşyaları (battaniye, yatak, su kabı) konutunu ya da
# ev eşyasını kaybeden / tahliye edilen haneler içindir. Ani başlangıçlı ve fiziksel yıkıma yol açan
# afetlerde (Van Wassenhove, 2006) dört koli tipinin tamamı gerekir. Kuraklık ve salgın gibi yavaş
# başlangıçlı afetlerde nüfus genellikle konutunda kalır; gıda, hijyen ve bebek bakım ihtiyacı
# sürerken battaniye/ev eşyası kiti beklenmez. Katsayılar MODEL VARSAYIMIDIR ve arayüzde değiştirilebilir.
# Soğuk iklim / kış: Sphere, soğuk iklimde ek battaniye ve ısı yalıtımı öngörür -> su ve battaniye katsayısı x2.
# ---------------------------------------------------------------------------
PROFIL_BARINMA_KAYBI = {"Temel Gıda": 1, "Hijyen": 1, "Bebek Bakım": 1, "Su ve Battaniye": 1}
PROFIL_YERINDE = {"Temel Gıda": 1, "Hijyen": 1, "Bebek Bakım": 1, "Su ve Battaniye": 0}
SOGUK_IKLIM_KATSAYISI = {"Su ve Battaniye": 2}

AFET_TURLERI = [
    # ad, EM-DAT grup / alt grup, (min, max, varsayılan gün), açıklama
    {"ad": "Deprem", "profil": PROFIL_BARINMA_KAYBI, "vw": "Doğal, ani", "grup": "Doğal / Jeofiziksel", "gun": (30, 180, 90),
     "not": "Ani başlangıçlı; barınma kaybı yaygın olduğundan destek uzun sürer."},
    {"ad": "Volkanik aktivite", "profil": PROFIL_BARINMA_KAYBI, "vw": "Doğal, ani", "grup": "Doğal / Jeofiziksel", "gun": (14, 120, 45),
     "not": "Tahliye süresine bağlı olarak değişir."},
    {"ad": "Kütle hareketi – kuru (kaya düşmesi vb.)", "profil": PROFIL_BARINMA_KAYBI, "vw": "Doğal, ani", "grup": "Doğal / Jeofiziksel", "gun": (7, 60, 21),
     "not": "Genellikle yerel ölçekli."},
    {"ad": "Sel / taşkın", "profil": PROFIL_BARINMA_KAYBI, "vw": "Doğal, ani", "grup": "Doğal / Hidrolojik", "gun": (15, 90, 30),
     "not": "Su çekilip konutlar kullanılabilir olana kadar."},
    {"ad": "Kütle hareketi – ıslak (heyelan, çamur akması)", "profil": PROFIL_BARINMA_KAYBI, "vw": "Doğal, ani", "grup": "Doğal / Hidrolojik", "gun": (7, 60, 21),
     "not": "Genellikle yerel ölçekli."},
    {"ad": "Fırtına (kasırga, tropik fırtına vb.)", "profil": PROFIL_BARINMA_KAYBI, "vw": "Doğal, ani", "grup": "Doğal / Meteorolojik", "gun": (7, 60, 21),
     "not": "Ani başlangıçlı; altyapı onarımına bağlı."},
    {"ad": "Aşırı sıcaklık (soğuk / sıcak hava dalgası)", "profil": PROFIL_BARINMA_KAYBI, "vw": "Doğal, ani (varsayım)", "grup": "Doğal / Meteorolojik", "gun": (7, 45, 14),
     "not": "Olayın süresiyle sınırlı."},
    {"ad": "Kuraklık", "profil": PROFIL_YERINDE, "vw": "Doğal, yavaş", "grup": "Doğal / Klimatolojik", "gun": (60, 180, 120),
     "not": "Yavaş başlangıçlı; uzun süreli gıda desteği."},
    {"ad": "Orman yangını", "profil": PROFIL_BARINMA_KAYBI, "vw": "Doğal, ani (varsayım)", "grup": "Doğal / Klimatolojik", "gun": (7, 45, 14),
     "not": "Tahliye ve geri dönüş süresine bağlı."},
    {"ad": "Salgın", "profil": PROFIL_YERINDE, "vw": "Doğal, yavaş (varsayım)", "grup": "Doğal / Biyolojik", "gun": (30, 180, 90),
     "not": "Hijyen ihtiyacı belirgin biçimde artar."},
    {"ad": "Endüstriyel kaza (kimyasal, patlama vb.)", "profil": PROFIL_BARINMA_KAYBI, "vw": "İnsan kaynaklı, ani", "grup": "Teknolojik / Endüstriyel kaza", "gun": (7, 60, 14),
     "not": "Tahliye bölgesinin büyüklüğüne bağlı."},
]

# ---------------------------------------------------------------------------
# NÜFUS PARAMETRELERİ
# ---------------------------------------------------------------------------
HANE_BUYUKLUGU = 3.08          # TÜİK, İstatistiklerle Aile 2025
# 0–23 aylık bebek oranı: 2024'te 937.559 canlı doğum (TÜİK, 2025); iki yıllık doğum
# / ~85,7 milyon nüfus ≈ %2,2. Bebek ölümleri ve göç ihmal edilmiştir (YAKLAŞIK DEĞER).
BEBEK_ORANI = 2.2              # %

# ---------------------------------------------------------------------------
# KOLİ TİPLERİ
# hedef: ihtiyaç hesabındaki birim ("Hane", "Kişi", "Bebek (0–23 ay)")
# birim_per_koli: bir kolinin kaç hedef birimine yettiği
# kapsama_gun: bir kolinin yettiği gün sayısı; 0 = tek seferlik dağıtım
# int / qty: tedarikçinin içerik tedarik süresi (saat) ve parti büyüklüğü (koli eşdeğeri)
#            -> önceki modelden (Tablo 3.1) korunan varsayılanlar
# ---------------------------------------------------------------------------
KOLI_TIPLERI = [
    {
        "ad": "Temel Gıda",
        "hedef": "Hane", "birim_per_koli": 1, "kapsama_gun": 15,
        "int": (12, 24), "qty": (15000, 40000),
        "sphere": "Gıda güvenliği ve beslenme",
        "icerik": [
            ("Tahıl (pirinç, bulgur, un, makarna)", "430 g/kişi/gün", "FOG Tablo III-8"),
            ("Bakliyat (mercimek, nohut, fasulye)", "30 g/kişi/gün", "FOG Tablo III-8"),
            ("Bitkisel yağ", "25 g/kişi/gün", "FOG Tablo III-8"),
            ("Zenginleştirilmiş karışım / konserve protein", "35 g/kişi/gün", "FOG Tablo III-8"),
            ("Şeker", "15 g/kişi/gün", "FOG Tablo III-8"),
            ("İyotlu tuz", "5 g/kişi/gün", "FOG Tablo III-8"),
            ("Enerji hedefi", "≈2.100 kcal/kişi/gün; enerjinin %10–12'si proteinden, %17'si yağdan",
             "Sphere 2018; WFP"),
        ],
        "dayanak": "Enerji hedefi Sphere (2018) ve WFP; örnek rasyon FOG Tablo III-8. "
                   "Kolinin bir haneye 15 gün yetmesi VARSAYIMDIR.",
    },
    {
        "ad": "Hijyen",
        "hedef": "Kişi", "birim_per_koli": 5, "kapsama_gun": 30,
        "int": (24, 48), "qty": (8000, 20000),
        "sphere": "WASH – Hijyen geliştirme (standart 1.2–1.3)",
        "icerik": [
            ("Banyo sabunu", "250 g/kişi/ay", "Sphere 2018, s. 100"),
            ("Çamaşır sabunu / deterjan", "200 g/kişi/ay", "Sphere 2018, s. 100"),
            ("Diş macunu", "75 ml (100 g)/kişi/ay", "Sphere 2011 (SSWM aktarımı)"),
            ("Diş fırçası", "1/kişi", "Sphere 2011 (SSWM aktarımı)"),
            ("Şampuan", "250 ml/hane/ay", "Sphere 2011 (SSWM aktarımı)"),
            ("Menstrüel hijyen malzemesi", "tek kullanımlık ped 15 adet/ay (veya yıkanabilir ped 6 adet/yıl), iç çamaşırı 6 adet/yıl, ek sabun 250 g/ay", "Sphere 2018 Hijyen std. 1.3 (Friendly Sphere 2026 özeti)"),
            ("Tıraş bıçağı, tarak, tırnak makası", "1/hane", "Sphere 2011 (SSWM aktarımı)"),
        ],
        "dayanak": "Miktarlar Sphere (2018) Hijyen geliştirme standardı 1.2–1.3. Kolinin 5 kişilik bir aileye "
                   "1 ay yetmesi UNICEF WASH ve onur kiti tasarımından alınmıştır.",
    },
    {
        "ad": "Bebek Bakım",
        "hedef": "Bebek (0–23 ay)", "birim_per_koli": 1, "kapsama_gun": 30,
        "int": (48, 96), "qty": (4000, 12000),
        "sphere": "WASH (çocuk dışkısı yönetimi) + Gıda dışı malzemeler",
        "icerik": [
            ("Bez (yıkanabilir: 12 adet; tek kullanımlık ise yerel uygulamaya göre)", "1 set/bebek",
             "Sphere 2004 NFI std. 2; Sphere 2018 s. 100"),
            ("Bebek losyonu", "250 ml/bebek/ay", "Sphere 2011 (SSWM aktarımı)"),
            ("Bebek battaniyesi", "en az 100×70 cm, 1/bebek", "Sphere 2004 NFI std. 1"),
            ("Lazımlık / kepçe", "1/hane", "Sphere 2018, s. 100"),
            ("Islak mendil, pişik kremi", "yerel uygulamaya göre", "VARSAYIM"),
            ("Mama, biberon, emzik", "KOLİYE KONMAZ; yalnızca ihtiyacı belirlenen bebeğe kontrollü verilir",
             "IFE Core Group 2017; Sphere 2018 Bebek ve küçük çocuk beslenmesi std. 4.1"),
        ],
        "dayanak": "Sphere çocuk dışkısı ve giysi/yatak standartları; mama dağıtımı IFE (2017) uyarınca koli dışı.",
    },
    {
        "ad": "Su ve Battaniye",
        "hedef": "Hane", "birim_per_koli": 1, "kapsama_gun": 0,
        "int": (36, 72), "qty": (6000, 15000),
        "sphere": "WASH – Su temini + Barınma ve yerleşim (ev eşyaları)",
        "icerik": [
            ("Su bidonu (taşıma + depolama)", "2 adet × 10–20 L/hane", "Sphere 2018, s. 100"),
            ("Battaniye", "kişi başına en az 1 (soğuk iklimde ek battaniye ve ısı yalıtımı)", "Sphere 2018 Barınma std. 4 (Friendly Sphere 2026 özeti)"),
            ("Yatak / uyku matı ve yatak örtüsü", "kişi başına 1", "Sphere 2018 Barınma std. 4 (Friendly Sphere 2026 özeti)"),
            ("Su ihtiyacı (bilgi)", "en az 15 L/kişi/gün; içme için 2,5–3 L", "Sphere 2018, s. 106–107"),
        ],
        "dayanak": "Tek seferlik dağıtılan hane kiti. İçme suyu sürekli ihtiyaçtır; paketli su ayrıca "
                   "verilecekse tabloya ayrı bir koli tipi eklenebilir.",
    },
]
