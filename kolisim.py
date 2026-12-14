"""
Afet Yardım Kolisi – Genel Tedarikçi Kapasite Simülasyonu (Streamlit arayüzü)

Akış:
  1) Afet türü, etkilenen kişi sayısı ve destek süresi seçilir (deterministik).
  2) Literatüre dayalı koli tipleri üzerinden ihtiyaç (tip bazında koli sayısı) hesaplanır.
  3) Tedarikçinin taahhüdü seçilir: ihtiyacın tamamı ya da toplam koli + tip yüzdeleri.
  4) Tedarikçinin deterministik kapasitesi (saatlik üretim, vardiya, tır, rampa) ve
     üretim sırası girilir; SimPy modeli tek koşu olarak çalıştırılır.
  5) Çıktı: taahhüdün ne sürede tamamlandığı ve destek süresi içinde ihtiyacın ne
     kadarının karşılandığı.
"""
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import afet_veri as A
from kolisim_model import AidSimulation, ihtiyac_hesapla, kumulatif_ihtiyac

st.set_page_config(page_title="Afet Yardım Kolisi Tedarikçi Simülasyonu", layout="wide")


def fmt(n):
    return f"{n:,.0f}".replace(",", ".")


# ---------------------------------------------------------------------------
# YAN PANEL: 1) AFET SENARYOSU
# ---------------------------------------------------------------------------
st.sidebar.header("1. Afet senaryosu")
tur_adlari = [t["ad"] for t in A.AFET_TURLERI]
tur_ad = st.sidebar.selectbox("Afet türü", tur_adlari, index=0,
                              help="Sınıflandırma: AFAD (2014) ve Van Wassenhove (2006) üst ayrımı; alt türler EM-DAT (CRED, 2023) / IRDR (2014).")
afet = next(t for t in A.AFET_TURLERI if t["ad"] == tur_ad)
gmin, gmax, gvar = afet["gun"]
st.sidebar.caption(f"**{afet['vw']}** başlangıçlı (Van Wassenhove, 2006) · EM-DAT: {afet['grup']} · {afet['not']}")

nufus = st.sidebar.slider("Etkilenen kişi sayısı", min_value=10_000, max_value=2_000_000,
                          value=100_000, step=10_000, format="%d")

st.sidebar.caption(
    f"{tur_ad} için destek süresinin **{gmin}–{gmax} gün** arasında olduğu varsayılmaktadır "
    f"(model varsayımı; çerçeve: IFRC DREF yardım evresi 3–4 ay, en fazla 6 ay)."
)
soguk = st.sidebar.checkbox("Soğuk iklim / kış koşulları", value=False,
                            help="Sphere barınma std. 4: soğuk iklimde ek battaniye ve ısı yalıtımı → su ve battaniye kolisi ×2")
aralik_disi = st.sidebar.checkbox("Aralık dışında bir süre gir", value=False)
if aralik_disi:
    gun = st.sidebar.number_input("Destek süresi (gün)", min_value=1, max_value=730, value=gvar, step=1)
else:
    gun = st.sidebar.slider("Destek süresi (gün)", min_value=gmin, max_value=gmax, value=gvar, step=1)
gun = int(gun)

mesafe = st.sidebar.slider("Tedarikçi deposundan afet bölgesine mesafe (km)", 10, 1500, 300, 10,
                           help="Deterministik girdi. Yol süresi = mesafe / tır hızı.")

with st.sidebar.expander("Nüfus varsayımları"):
    hane = st.number_input("Ortalama hane büyüklüğü (kişi)", 1.0, 10.0, A.HANE_BUYUKLUGU, 0.01,
                           help="TÜİK, İstatistiklerle Aile 2025: 3,08")
    bebek_orani = st.number_input("0–23 aylık bebek oranı (%)", 0.0, 10.0, A.BEBEK_ORANI, 0.1,
                                  help="TÜİK Doğum İstatistikleri 2024'ten yaklaşık hesap (≈%2,2)")

# ---------------------------------------------------------------------------
# YAN PANEL: 2) TEDARİKÇİ KAPASİTESİ (deterministik)
# ---------------------------------------------------------------------------
st.sidebar.header("2. Tedarikçi kapasitesi")
saatlik = st.sidebar.number_input("Saatlik üretim kapasitesi (koli/saat)", min_value=50, max_value=20_000,
                                  value=900, step=50,
                                  help="Bir vardiyada hattın saatte ürettiği koli. 900 × 8 saat = 7.200 koli/gün.")
vardiya = st.sidebar.radio("Vardiya sayısı (8'er saat)", [1, 2, 3], index=0, horizontal=True)
with st.sidebar.expander("Vardiya verim katsayıları"):
    st.caption("Ek vardiyalarda verim genellikle düşer. Varsayılan 0,80 ile çift vardiya ≈ 12.960 koli/gün "
               "(önceki modeldeki ~13.000 ile uyumlu).")
    v2 = st.slider("2. vardiya verimi", 0.3, 1.0, 0.80, 0.01)
    v3 = st.slider("3. vardiya verimi", 0.3, 1.0, 0.70, 0.01)
verimler = [1.0, v2, v3]
gunluk_kap = sum(saatlik * 8 * verimler[i] for i in range(vardiya))
st.sidebar.caption(f"Günlük üretim kapasitesi: **{fmt(gunluk_kap)} koli/gün**")

tir_sayisi = st.sidebar.number_input("Tır sayısı (filo)", min_value=1, max_value=500, value=10, step=1)
tir_kap = st.sidebar.number_input("Tır kapasitesi (koli)", min_value=100, max_value=5_000, value=1_500, step=100)
rampa = st.sidebar.number_input("Saatte yüklenebilen tır (rampa)", min_value=1, max_value=50, value=2, step=1)

# ---------------------------------------------------------------------------
# YAN PANEL: 3) STOKASTİK PARAMETRELER
# ---------------------------------------------------------------------------
with st.sidebar.expander("3. Stokastik parametreler"):
    hiz = st.slider("Tır hızı (km/saat)", 30, 110, (60, 80), 1)
    kaza = st.slider("Tır kaza/arıza oranı (%)", 0.0, 5.0, (1.0, 2.0), 0.1)
    ariza_aralik = st.slider("Tesis duruş sıklığı (saat)", 1, 72, (12, 18), 1)
    ariza_sure = st.slider("Tesis duruş süresi (dakika)", 0, 240, (0, 30), 5)
    tohum = st.number_input("Rastgele sayı tohumu (aynı tohum = aynı sonuç)", 0, 10**9, 2026, 1)

# ---------------------------------------------------------------------------
# ANA ALAN
# ---------------------------------------------------------------------------
st.title("Afet Yardım Kolisi: Tedarikçi Kapasite Simülasyonu")
st.markdown(
    "Bir özel sektör tedarikçisinin kendi üretim ve sevkiyat kapasitesiyle, seçilen afette ortaya çıkan "
    "yardım kolisi ihtiyacının **ne kadarını** ve **ne sürede** karşılayabildiğini gösterir. "
    "Afet, kişi sayısı, süre ve kapasite deterministik girdilerdir; tedarik, arıza ve sevkiyat süreçleri stokastiktir."
)

# --- Koli tipleri tablosu ---------------------------------------------------
st.header("Koli tipleri, üretim sırası ve tedarik süreleri")
st.caption(
    "Varsayılanlar Sphere El Kitabı ve ilgili kaynaklara dayanır (içerikler aşağıda). Satır ekleyerek yeni koli "
    "tipi tanımlanabilir. **Üretim sırası**: saatlik kapasite önce 1 numaralı tipe verilir, kalan kapasite sıradakine geçer."
)
varsayilan_tablo = pd.DataFrame([{
    "Etkin": True,
    "Koli tipi": k["ad"],
    "Üretim sırası": i + 1,
    "Hedef birim": k["hedef"],
    "Koli başına birim": k["birim_per_koli"],
    "Kapsama (gün, 0=tek sefer)": k["kapsama_gun"],
    "Tedarik aralığı min (sa)": k["int"][0],
    "Tedarik aralığı max (sa)": k["int"][1],
    "Parti min (koli)": k["qty"][0],
    "Parti max (koli)": k["qty"][1],
} for i, k in enumerate(A.KOLI_TIPLERI)])

tablo = st.data_editor(
    varsayilan_tablo, key="koli_tablosu", num_rows="dynamic", width="stretch", hide_index=True,
    column_config={
        "Hedef birim": st.column_config.SelectboxColumn(options=["Hane", "Kişi", "Bebek (0–23 ay)"], required=True),
        "Üretim sırası": st.column_config.NumberColumn(min_value=1, max_value=20, step=1),
        "Koli başına birim": st.column_config.NumberColumn(min_value=1, step=1,
                                                           help="Bir kolinin kaç hane/kişi/bebeğe yettiği"),
        "Kapsama (gün, 0=tek sefer)": st.column_config.NumberColumn(min_value=0, step=1),
    },
)
tablo = tablo.dropna(subset=["Koli tipi"])
tablo = tablo[tablo["Etkin"].fillna(False).astype(bool)].copy()
tablo = tablo.fillna({"Üretim sırası": 99, "Koli başına birim": 1, "Kapsama (gün, 0=tek sefer)": 0,
                      "Tedarik aralığı min (sa)": 24, "Tedarik aralığı max (sa)": 48,
                      "Parti min (koli)": 5000, "Parti max (koli)": 10000, "Hedef birim": "Hane"})
tablo["_satir"] = range(len(tablo))
tablo = tablo.sort_values(["Üretim sırası", "_satir"])

if tablo.empty:
    st.warning("En az bir koli tipi etkin olmalıdır.")
    st.stop()

uretim_kurali = st.radio(
    "Üretim kuralı",
    ["Sıralı öncelik (tablodaki üretim sırası)", "Paylı (kapasite kalan taleple orantılı bölünür)"],
    horizontal=True,
)
mod = "sirali" if uretim_kurali.startswith("Sıralı") else "payli"
if mod == "sirali":
    st.caption("Üretim sırası: " + " → ".join(tablo["Koli tipi"]))

kits = [{"ad": r["Koli tipi"], "hedef": r["Hedef birim"], "birim_per_koli": int(r["Koli başına birim"]),
         "kapsama_gun": int(r["Kapsama (gün, 0=tek sefer)"]),
         "int": (float(min(r["Tedarik aralığı min (sa)"], r["Tedarik aralığı max (sa)"])),
                 float(max(r["Tedarik aralığı min (sa)"], r["Tedarik aralığı max (sa)"]))),
         "qty": (int(min(r["Parti min (koli)"], r["Parti max (koli)"])),
                 int(max(r["Parti min (koli)"], r["Parti max (koli)"])))}
        for _, r in tablo.iterrows()]

# --- Afet türüne göre koli katsayıları -----------------------------------------------
with st.expander(f"Afet türüne göre koli katsayıları ({tur_ad})"):
    st.caption("0 = bu afette gerekmez, 1 = standart. Ani başlangıçlı ve yıkıcı afetlerde dört koli de gerekir; "
               "kuraklık ve salgında nüfus genellikle konutunda kalır, battaniye/ev eşyası kiti beklenmez "
               "(model varsayımı; gerekçe tez Bölüm 2.4). Kış seçiliyse su ve battaniye ×2 (Sphere).")
    kcols = st.columns(len(kits))
    for c, k in zip(kcols, kits):
        vars_k = afet["profil"].get(k["ad"], 1) * (A.SOGUK_IKLIM_KATSAYISI.get(k["ad"], 1) if soguk else 1)
        k["katsayi"] = c.number_input(k["ad"], 0.0, 5.0, float(vars_k), 0.1)

# --- İhtiyaç hesabı ------------------------------------------------------------
ihtiyac = ihtiyac_hesapla(nufus, gun, hane, bebek_orani, kits)
toplam_ihtiyac = sum(r["koli"] for r in ihtiyac)
if toplam_ihtiyac <= 0:
    st.warning("Seçilen afet türü ve katsayılarla koli ihtiyacı sıfır çıktı; en az bir katsayıyı 0'dan büyük yapın.")
    st.stop()

st.header("İhtiyaç hesabı")
st.markdown(
    f"**{tur_ad}** · **{fmt(nufus)} kişi** (≈{fmt(math.ceil(nufus / hane))} hane, "
    f"≈{fmt(math.ceil(nufus * bebek_orani / 100))} bebek) · **{gun} gün** destek → "
    f"toplam **{fmt(toplam_ihtiyac)} koli**. İhtiyacın tamamını süre içinde karşılamak için ortalama "
    f"**{fmt(toplam_ihtiyac / gun)} koli/gün** gerekir; tedarikçinin günlük kapasitesi {fmt(gunluk_kap)} koli."
)
df_ih = pd.DataFrame([{
    "Koli tipi": r["ad"], "Hedef birim": k["hedef"], "Birim sayısı": r["birim"],
    "Kapsama (gün, 0=tek sefer)": r["kapsama_gun"], "Afet katsayısı": r["katsayi"], "Dağıtım turu": r["tur"],
    "Tur başına koli": r["koli_per_tur"], "Toplam koli": r["koli"],
    "Pay (%)": round(100 * r["koli"] / toplam_ihtiyac, 1) if toplam_ihtiyac else 0,
} for r, k in zip(ihtiyac, kits)])
st.dataframe(df_ih, width="stretch", hide_index=True)
st.caption("Koli = ⌈afet katsayısı × birim sayısı / koli başına birim⌉ × ⌈destek süresi / kapsama günü⌉; tek seferlik tiplerde tur = 1.")

with st.expander("Koli tiplerinin içerikleri ve dayanakları"):
    for k in A.KOLI_TIPLERI:
        st.markdown(f"**{k['ad']} kolisi** — Sphere karşılığı: *{k['sphere']}*")
        st.table(pd.DataFrame(k["icerik"], columns=["Kalem", "Miktar", "Kaynak"]))
        st.caption(k["dayanak"])
    st.markdown("**Kaynaklar**")
    for v in A.KAYNAKLAR.values():
        st.markdown(f"- {v}")

# --- Tedarikçi taahhüdü ---------------------------------------------------------
st.header("Tedarikçi taahhüdü")
taahhut_modu = st.radio("Tedarikçi ne kadar koli üstleniyor?",
                        ["İhtiyacın tamamı", "Toplam koli + koli tipi yüzdeleri"], horizontal=True)
if taahhut_modu == "İhtiyacın tamamı":
    talepler = {r["ad"]: r["koli"] for r in ihtiyac}
else:
    toplam_taahhut = st.number_input("Toplam koli", min_value=1_000, max_value=10_000_000,
                                     value=min(20_000, max(1_000, toplam_ihtiyac)), step=1_000)
    cols = st.columns(len(ihtiyac))
    paylar = {}
    for c, r in zip(cols, ihtiyac):
        varsayilan = round(100 * r["koli"] / toplam_ihtiyac, 1) if toplam_ihtiyac else 0.0
        paylar[r["ad"]] = c.number_input(f"{r['ad']} (%)", 0.0, 100.0, float(varsayilan), 0.5)
    pay_top = sum(paylar.values())
    if abs(pay_top - 100) > 0.01:
        st.warning(f"Yüzdelerin toplamı %{pay_top:.1f}; hesaplamada 100'e oranlanacaktır.")
    talepler = {ad: int(toplam_taahhut * p / pay_top) if pay_top else 0 for ad, p in paylar.items()}
    if pay_top:   # yuvarlama farkını en büyük paya ekle (toplam = girilen koli)
        en_buyuk = max(paylar, key=paylar.get)
        talepler[en_buyuk] += int(toplam_taahhut) - sum(talepler.values())
    st.caption("Varsayılan yüzdeler ihtiyaç hesabındaki paylardır.")

# ---------------------------------------------------------------------------
# SİMÜLASYON
# ---------------------------------------------------------------------------
if st.sidebar.button("Simülasyonu başlat", type="primary"):
    box_types = [{"ad": k["ad"], "demand": talepler[k["ad"]], "int_range": k["int"], "qty_range": k["qty"]}
                 for k in kits]
    max_gun = int(min(1095, max(365, 3 * gun)))
    with st.spinner("Simülasyon çalışıyor..."):
        sim = AidSimulation(
            box_types=box_types, distance=mesafe,
            hourly_capacity=saatlik, shifts=vardiya, shift_efficiency=verimler,
            fleet_size=int(tir_sayisi), tir_capacity=int(tir_kap), docks_per_hour=int(rampa),
            speed_range=hiz, breakdown_dur_range=ariza_sure, breakdown_int_range=ariza_aralik,
            accident_prob_range=kaza, production_mode=mod, max_days=max_gun, seed=int(tohum),
            enable_logging=True,
        ).run()

    teslim_D = sim.delivered_by_day(gun)
    toplam_teslim_D = sum(teslim_D.values())
    karsilama = 100 * toplam_teslim_D / toplam_ihtiyac if toplam_ihtiyac else 0
    taahhut_top = sim.target_boxes
    bitis_gun = sim.env.now / 24

    st.write("---")
    st.header("Sonuçlar")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Taahhüt (koli)", fmt(taahhut_top))
    c2.metric("Taahhüdün tamamlanma süresi",
              f"{bitis_gun:.1f} gün" if sim.completed else f"> {max_gun} gün")
    c3.metric(f"{gun}. gün sonunda teslim", fmt(toplam_teslim_D))
    c4.metric("Destek süresinde ihtiyaç karşılama", f"%{karsilama:.1f}")

    if sim.completed:
        sure_txt = (f"taahhüt edilen {fmt(taahhut_top)} koliyi **{bitis_gun:.1f} günde** teslim eder"
                    + (" (destek süresi içinde)." if bitis_gun <= gun else f" (destek süresini {bitis_gun - gun:.1f} gün aşar)."))
    else:
        sure_txt = f"taahhüdü {max_gun} günlük simülasyon ufkunda tamamlayamaz."
    st.success(
        f"Bu tedarikçi ({fmt(gunluk_kap)} koli/gün, {tir_sayisi} tır × {fmt(tir_kap)} koli) {sure_txt} "
        f"{gun} günlük destek süresi sonunda ihtiyacın **%{karsilama:.1f}**'ini karşılamış olur."
    )

    satirlar = []
    for r in ihtiyac:
        bt = next((b for b in sim.box_types if b["ad"] == r["ad"]), None)
        d = teslim_D.get(r["ad"], 0)
        satirlar.append({
            "Koli tipi": r["ad"], "İhtiyaç": r["koli"], "Taahhüt": talepler[r["ad"]],
            f"{gun}. gün sonunda teslim": d,
            "İhtiyaç karşılama (%)": round(100 * d / r["koli"], 1) if r["koli"] else 0,
            "Taahhüdün tamamlandığı gün": round(bt["completion_time"] / 24, 1) if bt and bt["completion_time"] else None,
        })
    st.dataframe(pd.DataFrame(satirlar), width="stretch", hide_index=True)

    # Kümülatif ihtiyaç - teslimat grafiği
    son_gun = max(gun, math.ceil(bitis_gun))
    gunler = list(range(1, son_gun + 1))
    ihtiyac_egri = [sum(kumulatif_ihtiyac(r, g - 1) for r in ihtiyac) for g in gunler]
    teslim_egri = [sum(sim.delivered_by_day(g).values()) for g in gunler]
    geride = sum(1 for g, i_, t_ in zip(gunler, ihtiyac_egri, teslim_egri) if g <= gun and t_ < i_)
    st.markdown(
        f"Destek süresinin **{geride} / {gun}** gününde kümülatif teslimat, kümülatif ihtiyacın gerisinde kalmıştır "
        "(tekrarlı kolilerde ihtiyaç her dağıtım turunun başında doğar; tek seferlik koliler 1. günde gereklidir)."
    )
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=gunler, y=ihtiyac_egri, name="Kümülatif ihtiyaç", line=dict(dash="dash")))
    fig.add_trace(go.Scatter(x=gunler, y=teslim_egri, name="Kümülatif teslimat"))
    fig.add_vline(x=gun, line_dash="dot", annotation_text="Destek süresi sonu")
    fig.update_layout(title="İhtiyaç ve teslimat (toplam koli)", xaxis_title="Gün", yaxis_title="Koli",
                      height=420)
    st.plotly_chart(fig, width="stretch")

    fig2 = go.Figure()
    for b in sim.box_types:
        fig2.add_trace(go.Scatter(x=gunler, y=[sim.delivered_by_day(g)[b["ad"]] for g in gunler], name=b["ad"]))
    fig2.update_layout(title="Koli tipine göre kümülatif teslimat", xaxis_title="Gün", yaxis_title="Koli",
                       height=380)
    st.plotly_chart(fig2, width="stretch")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tır seferi", fmt(sim.tir_trips))
    c2.metric("Tır kazası", sim.accident_count)
    c3.metric("Tesis duruşu (saat)", f"{sim.total_maintenance_time:.1f}")
    c4.metric("Kaza nedeniyle yeniden üretim (koli)", fmt(max(0, sim.total_produced - sim.target_boxes)))

    with st.expander("Olay günlüğü"):
        st.dataframe(pd.DataFrame(sim.logs), width="stretch")
else:
    st.info("Parametreleri seçip yan paneldeki **Simülasyonu başlat** düğmesine basın.")
