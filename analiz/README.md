# Sağlamlık analizleri (tez Bölüm 4.8 ve Ek B)

> **Not (Aralık 2026):** Ana uygulama genel tedarikçi modeline dönüştürüldü. Bu klasördeki
> `kolisim_core.py` önceki (15 senaryolu) modelin kopyasıdır ve tezin önceki sürümündeki
> sonuçları yeniden üretmek için olduğu gibi bırakılmıştır.

Bu klasör, tezin Bölüm 4.8’indeki ek deneyleri üreten betikleri içerir.
Betikler, `kolisim.py`’deki simülasyon modelini Streamlit arayüzü olmadan, Bölüm 3.9.1’deki
sabit parametrelerle (80.000 koli, 300 km, tek vardiya, varsayılan tedarik ve risk
parametreleri) koşturur.

| Dosya | İçerik |
|---|---|
| `kolisim_core.py` | `kolisim.py`’deki `AidSimulation` sınıfı ve metrik/normalizasyon fonksiyonlarının arayüzden bağımsız, birebir kopyası |
| `saglamlik_analizi.py` | 15 senaryo × 100 replikasyonluk deneyin 20 bağımsız tekrarı (30.000 koşu): sıra kararlılığı, %95 güven aralıkları, tek yönlü varyans analizi, işçilik maliyeti duyarlılığı |
| `oncelik_deneyi.py` | Üretim öncelik sırasının (bebek/bakım öne alındığında) kritik kapsamaya etkisi; bebek/bakım stoğuna 8.000 adet eklenmesinin tamamlanma süresine etkisi |
| `sekiller_saglamlik.py` | Şekil 4.7 ve Şekil 4.8’in çizimi |

Sonuç dosyaları (`sonuclar_saglamlik.json`, `sonuclar_oncelik.json`) ile Şekil 4.7 ve 4.8’in PNG
dosyaları depoya konmamıştır; aşağıdaki komutlar çalıştırıldığında bu klasörde oluşur ve sabit
tohumlar sayesinde tezde raporlanan değerlerle birebir aynıdır.

## Çalıştırma

```bash
cd analiz
pip install -r requirements.txt
python3 saglamlik_analizi.py 20     # yaklaşık 1–3 dakika
python3 oncelik_deneyi.py
python3 sekiller_saglamlik.py .
```

Sabit tohumlar (20260000–20260019; öncelik deneyinde 777+i ve 11) kullanıldığından sonuçlar
birebir yeniden üretilir. `kolisim.py`’deki model değişirse `kolisim_core.py` da aynı biçimde
güncellenmelidir.
