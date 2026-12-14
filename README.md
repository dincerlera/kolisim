# kolisim – Afet yardım kolisi tedarikçi kapasite simülasyonu

Herhangi bir özel sektör tedarikçisinin kendi üretim hattı, vardiyası ve tır filosuyla bir afette
ortaya çıkan yardım kolisi ihtiyacının **ne kadarını** ve **ne sürede** karşılayabildiğini gösteren
SimPy + Streamlit modeli. Canlı uygulama: https://kolisim.streamlit.app

## Akış

1. **Afet senaryosu (deterministik):** afet türü (EM-DAT / IRDR sınıflandırması), etkilenen kişi
   sayısı (10.000–2.000.000, 10.000'lik adım) ve destek süresi (türe göre varsayılan aralıktan seçilir).
2. **İhtiyaç hesabı:** Sphere temelli koli tipleri (Temel Gıda, Hijyen, Bebek Bakım, Su ve Battaniye)
   için `⌈birim / koli başına birim⌉ × ⌈süre / kapsama günü⌉`. İçerikler ve kaynaklar `afet_veri.py`'de.
3. **Tedarikçi taahhüdü:** ihtiyacın tamamı ya da toplam koli + koli tipi yüzdeleri.
4. **Kapasite (deterministik):** saatlik üretim, vardiya sayısı (8'er saat) ve verimleri, tır sayısı,
   tır kapasitesi, saatlik yükleme rampası, mesafe; üretim sırası ve kuralı (sıralı / paylı).
5. **Stokastik süreçler:** içerik tedarik aralığı ve parti büyüklüğü (koli tipine göre), tesis
   duruşları, tır hızı ve kazası. Tek koşu; tohum girilerek sonuç sabitlenebilir.

Çıktılar: taahhüdün tamamlanma süresi, destek süresi sonunda ihtiyacın karşılanma oranı (tip bazında),
kümülatif ihtiyaç–teslimat grafiği, tır seferi, kaza ve duruş özetleri, olay günlüğü.

## Dosyalar

| Dosya | İçerik |
|---|---|
| `kolisim.py` | Streamlit arayüzü (Streamlit Cloud giriş dosyası) |
| `kolisim_model.py` | SimPy modeli ve ihtiyaç hesabı; arayüzden bağımsız |
| `afet_veri.py` | Afet türleri, koli tipleri, içerikler, varsayılanlar ve kaynaklar |
| `analiz/` | Tezin önceki sürümündeki (15 senaryo, Migros) sağlamlık deneyleri; eski modelin kopyasıyla çalışır |

## Çalıştırma

```bash
pip install -r requirements.txt
streamlit run kolisim.py
```
