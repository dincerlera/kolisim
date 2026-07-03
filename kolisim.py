import streamlit as st
import simpy
import random
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go

# ---------------------------------------------------------
# SİMÜLASYON SINIFI VE FONKSİYONLARI
# ---------------------------------------------------------
class AidSimulation:
    def __init__(self, distance, shift, box_types,
                 speed_range,
                 breakdown_dur_range, breakdown_int_range, accident_prob_range,
                 enable_logging=False):

        self.env = simpy.Environment()

        # Koli tipleri: her tipin KENDİ içerik stoğu ve KENDİ tedarik süresi (lead time) vardır.
        # box_types öğesi: {"ad", "demand", "int_range", "qty_range"}
        self.box_types = box_types
        for bt in self.box_types:
            bt["stock"] = simpy.Container(self.env, init=0, capacity=float('inf'))
            bt["finished"] = simpy.Container(self.env, init=0, capacity=float('inf'))
            bt["produced"] = 0
            bt["shipped"] = 0
            bt["delivered"] = 0
            bt["completion_time"] = None   # bu tipin talebi tamamen teslim edildiği an

        # Toplam hedef = tüm koli tiplerinin taleplerinin toplamı
        self.target_boxes = sum(bt["demand"] for bt in self.box_types)
        self.distance = distance

        # Vardiya seçimi -> günlük üretim kapasitesi
        # Tek vardiya: 7.200 koli/gün | İki vardiya: ~13.000 koli/gün (iki katı DEĞİL)
        self.shift = shift
        self.daily_capacity = 7200 if shift == 1 else 13000
        self.hourly_capacity = round(self.daily_capacity / 24)  # ~300 (tek) / ~542 (çift)

        # Kamyon kaldırıldı. Tır her zaman hazır; saatte en fazla 2 tır yüklenir.
        self.tir_per_hour = 2
        self.tir_capacity = 1500
        self.speed_range = speed_range
        self.breakdown_dur_range = breakdown_dur_range
        self.breakdown_int_range = breakdown_int_range

        self.accident_rate = random.uniform(accident_prob_range[0], accident_prob_range[1]) / 100.0

        self.total_shipped = 0
        self.total_delivered = 0
        self.completion_event = self.env.event()
        self.is_under_maintenance = False

        self.accident_count = 0
        self.total_maintenance_time = 0
        self.total_produced = 0
        self.tir_trips = 0   # yola çıkan toplam tır sayısı (maliyet için)

        self.enable_logging = enable_logging
        self.logs = []

    def log_event(self, time, event_type, details):
        if self.enable_logging:
            self.logs.append({
                "Saat": round(time, 2),
                "Olay": event_type,
                "Detay": details,
                "Ulaşan Toplam Koli": self.total_delivered
            })

    def supplier_process(self, bt):
        # Her koli tipinin tedarikçisi kendi süresi (int_range) ve miktarıyla (qty_range) çalışır.
        initial_supply = int(random.uniform(*bt["qty_range"]))
        yield bt["stock"].put(initial_supply)
        self.log_event(self.env.now, f"İlk Tedarik ({bt['ad']})", f"{initial_supply} adet {bt['ad']} içeriği stoka girdi.")

        while self.total_delivered < self.target_boxes:
            supply_interval = random.uniform(*bt["int_range"])
            yield self.env.timeout(supply_interval)
            supply_qty = int(random.uniform(*bt["qty_range"]))
            yield bt["stock"].put(supply_qty)
            self.log_event(self.env.now, f"Tedarik ({bt['ad']})", f"{supply_qty} adet stoka girdi. (Mevcut: {bt['stock'].level:.0f})")

    def maintenance_process(self):
        while self.total_delivered < self.target_boxes:
            interval = random.uniform(*self.breakdown_int_range)
            if interval == 0:
                interval = 0.1
            yield self.env.timeout(interval)

            duration_mins = random.uniform(*self.breakdown_dur_range)
            duration_hours = duration_mins / 60.0

            self.is_under_maintenance = True
            self.total_maintenance_time += duration_hours
            self.log_event(self.env.now, "Üretim Duruşu", f"Arıza/Bakım başladı. ({duration_mins:.0f} dk)")

            yield self.env.timeout(duration_hours)
            self.is_under_maintenance = False
            self.log_event(self.env.now, "Üretim Başladı", "Arıza/Bakım tamamlandı.")

    def production_process(self):
        while self.total_delivered < self.target_boxes:
            yield self.env.timeout(1)

            if self.is_under_maintenance:
                continue

            # Saatlik vardiya kapasitesi koli tipleri arasında paylaşılır.
            # Her tip, kendi stoğu ve kalan talebi kadar üretilebilir; bir tip
            # stoksuzsa (uzun tedarik süresi) üretilemez ve toplam tamamlanmayı geciktirir.
            remaining_capacity = self.hourly_capacity
            for bt in self.box_types:
                if remaining_capacity <= 0:
                    break
                # Bu tip için hâlâ üretilmesi gereken miktar.
                # (Kazada shipped düştüğü için bu değer artar -> kayıp koli yeniden üretilir.)
                type_outstanding = bt["demand"] - bt["shipped"] - bt["finished"].level
                if type_outstanding <= 0:
                    continue
                amount = int(min(remaining_capacity, bt["stock"].level, type_outstanding))
                if amount > 0:
                    # Önce bitmiş havuza ekle (karar ile commit arasında yield yok -> tavan korunur),
                    # sonra hammaddeyi tüket. Aksi halde aynı saatte araya giren sevkiyat fazla üretime yol açar.
                    yield bt["finished"].put(amount)
                    yield bt["stock"].get(amount)
                    bt["produced"] += amount
                    self.total_produced += amount
                    remaining_capacity -= amount
                    self.log_event(self.env.now, f"Üretim ({bt['ad']})", f"{amount} {bt['ad']} kolisi üretildi.")

    def logistics_process(self):
        while self.total_delivered < self.target_boxes:
            yield self.env.timeout(1)

            # Kamyon kaldırıldı. Tır her zaman hazır; saatte en fazla 2 tır yüklenir.
            # Her tır TEK bir koli tipini taşır ve YALNIZCA DOLU kalkar (tam kapasite).
            # İstisna: bir tipin kalan talebi bir tırdan azsa, o tipin SON partisi
            # kısmi yüklenir (yoksa o tip asla tam tır dolduramaz ve sistem kilitlenir).
            for _ in range(self.tir_per_hour):
                candidates = []
                for bt in self.box_types:
                    remaining = bt["demand"] - bt["shipped"]
                    if remaining <= 0:
                        continue
                    lvl = bt["finished"].level
                    if lvl >= self.tir_capacity:
                        candidates.append((bt, self.tir_capacity))      # tam yük
                    elif lvl >= remaining:
                        candidates.append((bt, int(remaining)))         # son parti (< 1 tır)
                if not candidates:
                    break
                bt, load = max(candidates, key=lambda c: c[1])
                # Sayaçları yield'den ÖNCE güncelle (atomik tutarlılık)
                bt["shipped"] += load
                self.total_shipped += load
                self.tir_trips += 1
                yield bt["finished"].get(load)
                self.env.process(self.vehicle_delivery(load, bt))

    def vehicle_delivery(self, amount, bt):
        speed = random.uniform(*self.speed_range)
        travel_time = self.distance / speed

        self.log_event(self.env.now, "Sevkiyat Çıkışı", f"{amount} adet {bt['ad']} kolisi yüklü tır yola çıktı. (Hız: {speed:.1f} km/s)")

        if random.random() < self.accident_rate:
            yield self.env.timeout(travel_time / 2)
            self.accident_count += 1
            bt["shipped"] -= amount
            self.total_shipped -= amount
            self.log_event(self.env.now, "Kaza/İptal", f"Tır kaza yaptı. {amount} adet {bt['ad']} kolisi teslim edilemedi (yeniden üretilecek).")
        else:
            yield self.env.timeout(travel_time)
            bt["delivered"] += amount
            self.total_delivered += amount
            if bt["completion_time"] is None and bt["delivered"] >= bt["demand"]:
                bt["completion_time"] = self.env.now
            self.log_event(self.env.now, "Teslimat", f"{bt['ad']} kolisi ulaştı. Adet: {amount}")

            if self.total_delivered >= self.target_boxes:
                if not self.completion_event.triggered:
                    self.completion_event.succeed()

    def run(self):
        for bt in self.box_types:
            self.env.process(self.supplier_process(bt))
        self.env.process(self.maintenance_process())
        self.env.process(self.production_process())
        self.env.process(self.logistics_process())

        self.env.run(until=self.completion_event)
        return self.logs


# ---------------------------------------------------------
# KARAR DESTEK: METRİK HESAPLAMA VE NORMALİZASYON
# ---------------------------------------------------------
def hesapla_metrikler(sim, distance, shift, cost):
    """Tamamlanmış bir simülasyondan 5 ham karar kriterini üretir (hepsinde düşük = iyi)."""
    days = sim.env.now / 24.0
    labor_daily = cost["labor_daily_single"] * (cost["double_factor"] if shift == 2 else 1.0)
    labor = days * labor_daily
    transport = sim.tir_trips * distance * cost["km_unit"]
    production = sim.total_produced * cost["box_unit"]
    total_cost = labor + transport + production

    # Kesinti indeksi: kaza sayısı + duruş süresinin gün karşılığı
    disruption = sim.accident_count + (sim.total_maintenance_time / 24.0)

    # İsraf: hedefin üzerinde üretilen koli (kaza kayıplarının yeniden üretimi)
    waste = max(0, sim.total_produced - sim.target_boxes)

    # Kritik kapsama: Bebek/Bakım tipinin tamamlanma zamanı; yoksa en geç tamamlanan tip
    crit = None
    for bt in sim.box_types:
        if "Bebek" in bt["ad"]:
            crit = bt["completion_time"]
            break
    if crit is None:
        comps = [bt["completion_time"] for bt in sim.box_types if bt["completion_time"] is not None]
        crit = max(comps) if comps else sim.env.now

    return {"time": sim.env.now, "cost": total_cost,
            "disruption": disruption, "waste": waste, "critical": crit}


def normalize_skorlar(rows, keys):
    """Senaryolar arası min-max ile 0–100 skor (düşük ham değer -> yüksek skor = daha iyi).
    Fark %2'den küçükse o eksen ayırt edici sayılmaz ve tüm senaryolar 100 alır."""
    for r in rows:
        r["scores"] = {}
    for k in keys:
        vals = [r[k] for r in rows]
        lo, hi = min(vals), max(vals)
        spread = hi - lo
        flat = (spread <= 1e-9) or (hi > 0 and spread / hi < 0.02)
        for r in rows:
            r["scores"][k] = 100.0 if flat else 100.0 * (hi - r[k]) / spread
    return rows

# ---------------------------------------------------------
# STREAMLIT ÖN YÜZ (ARAYÜZ)
# ---------------------------------------------------------
st.set_page_config(page_title="Stokastik Lojistik Simülasyonu", layout="wide")

st.sidebar.header("Senaryo Parametreleri")
target_boxes_range = st.sidebar.slider("Gereken Koli Sayısı", min_value=10000, max_value=400000, value=(50000, 100000), step=1000)
distance = st.sidebar.slider("Mesafe (km)", min_value=50, max_value=750, value=300, step=10)

st.sidebar.subheader("Üretim Vardiyası")
shift_label = st.sidebar.radio(
    "Vardiya Seçimi",
    options=["Tek Vardiya (7.200 koli/gün)", "İki Vardiya (~13.000 koli/gün)"],
    index=0
)
shift = 1 if shift_label.startswith("Tek") else 2

st.sidebar.subheader("Koli Tipleri ve Tedarik Süreleri")
st.sidebar.caption("Her koli tipinin kendi talep payı, tedarik süresi (lead time) ve tedarik miktarı vardır.")

# Araştırma temelli varsayılanlar: temel gıda hızlı/bol; bebek/bakım yavaş ve değişken (kritik darboğaz).
box_type_defaults = [
    {"ad": "Temel Gıda",           "int": (12, 24), "qty": (15000, 40000)},
    {"ad": "Hijyen",               "int": (24, 48), "qty": (8000, 20000)},
    {"ad": "Bebek / Bakım",        "int": (48, 96), "qty": (4000, 12000)},
    {"ad": "Diğer (Su/Battaniye)", "int": (36, 72), "qty": (6000, 15000)},
]

box_type_config = []
for d in box_type_defaults:
    with st.sidebar.expander(f"{d['ad']} kolisi", expanded=False):
        int_range = st.slider("Tedarik süresi (saat)", min_value=1, max_value=168, value=d["int"], step=1, key=f"int_{d['ad']}")
        qty_range = st.slider("Tedarik miktarı", min_value=1000, max_value=100000, value=d["qty"], step=1000, key=f"qty_{d['ad']}")
    box_type_config.append({"ad": d["ad"], "int_range": int_range, "qty_range": qty_range})

st.sidebar.subheader("Dağılım Senaryoları (radar)")
st.sidebar.caption("Radar, koli tipi talep dağılımı senaryolarını karşılaştırır. Paylar: Gıda/Hijyen/Bebek/Diğer (%).")

# Talep dağılımı senaryoları (G/H/B/D %). Mesafe sabittir; radar dağılımları karşılaştırır.
DAGILIM_SENARYOLARI = {
    "Referans (50/20/15/15)":            (50, 20, 15, 15),
    "Eşit dağılım (25/25/25/25)":        (25, 25, 25, 25),
    "Gıda ağırlıklı (70/10/10/10)":      (70, 10, 10, 10),
    "Hijyen ağırlıklı (10/70/10/10)":    (10, 70, 10, 10),
    "Bebek ağırlıklı (10/10/70/10)":     (10, 10, 70, 10),
    "Su/Batt. ağırlıklı (10/10/10/70)":  (10, 10, 10, 70),
    "Sadece Temel Gıda (100/0/0/0)":     (100, 0, 0, 0),
    "Sadece Hijyen (0/100/0/0)":         (0, 100, 0, 0),
    "Sadece Bebek/Bakım (0/0/100/0)":    (0, 0, 100, 0),
    "Sadece Su+Battaniye (0/0/0/100)":   (0, 0, 0, 100),
    "Gıda+Hijyen (50/50/0/0)":           (50, 50, 0, 0),
    "Bebek+Su/Batt. (0/0/50/50)":        (0, 0, 50, 50),
    "Akut ilk müdahale (40/15/10/35)":   (40, 15, 10, 35),
    "Uzamış kriz (35/30/20/15)":         (35, 30, 20, 15),
    "Kış koşulları (30/15/15/40)":       (30, 15, 15, 40),
}
secili_senaryolar = st.sidebar.multiselect(
    "Karşılaştırılacak dağılımlar",
    options=list(DAGILIM_SENARYOLARI.keys()),
    default=list(DAGILIM_SENARYOLARI.keys())[:4],
)

st.sidebar.subheader("Tır ve Lojistik")
st.sidebar.caption("Tır her zaman hazır · saatte 2 tır × 1.500 koli")
speed_range = st.sidebar.slider("Tır Hızı (km/saat)", min_value=30, max_value=110, value=(60, 80), step=1)
accident_prob_range = st.sidebar.slider("Tır Kaza/Arıza Oranı (%)", min_value=0.0, max_value=2.0, value=(1.0, 2.0), step=0.1)

st.sidebar.subheader("Tesis Arıza/Bakım")
breakdown_int_range = st.sidebar.slider("Duruş Sıklığı (Saat)", min_value=0, max_value=24, value=(12, 18), step=1)
breakdown_dur_range = st.sidebar.slider("Duruş Süresi (Dakika)", min_value=0, max_value=120, value=(0, 30), step=5)

st.sidebar.markdown("---")
st.sidebar.subheader("Simülasyon Ayarları")
num_runs = st.sidebar.slider("Simülasyon Koşu Sayısı", min_value=30, max_value=1000, value=30, step=10)

with st.sidebar.expander("Maliyet parametreleri"):
    cost_box_unit = st.slider("Birim koli maliyeti", 1, 50, 15, 1)
    cost_km_unit = st.slider("Tır km başına maliyet", 1, 100, 50, 1)
    cost_labor_daily = st.slider("Günlük vardiya işçiliği (tek)", 100000, 300000, 216000, 1000)
    cost_double_factor = st.slider("Çift vardiya maliyet çarpanı", 1.0, 2.0, 1.8, 0.1)

cost_params = {
    "box_unit": cost_box_unit, "km_unit": cost_km_unit,
    "labor_daily_single": cost_labor_daily, "double_factor": cost_double_factor,
}

# Başlığın dinamik hale getirilmesi
st.title("Migros Yardım Kolisi Operasyonu: Karar Destek Simülasyonu")
st.markdown(f"Farklı **koli tipi dağılım senaryoları** için sistem her biri **{num_runs} kez** çalıştırılır; beş karar kriteri "
            f"(yanıt hızı, maliyet etkinliği, güvenilirlik, kaynak verimliliği, kritik kapsama) örümcek ağı grafiğinde karşılaştırılır.")

CRIT_KEYS = ["time", "cost", "disruption", "waste", "critical"]
CRIT_LABELS = ["Yanıt hızı", "Maliyet etkinliği", "Güvenilirlik", "Kaynak verimliliği", "Kritik kapsama"]

if st.sidebar.button("Başlat", type="primary"):
    # Senaryo hedefi tüm dağılımlarda sabit tutulur (adil karşılaştırma)
    target_boxes = int(random.uniform(target_boxes_range[0], target_boxes_range[1]))
    senaryolar = secili_senaryolar or list(DAGILIM_SENARYOLARI.keys())[:4]

    with st.spinner(f"{target_boxes:,} koli için {len(senaryolar)} dağılım × {num_runs} replikasyon hesaplanıyor..."):
        progress_bar = st.progress(0)
        total_iter = len(senaryolar) * num_runs
        done = 0
        sample_logs = []
        scenario_rows = []

        for si, sname in enumerate(senaryolar):
            paylar = DAGILIM_SENARYOLARI[sname]
            acc = {k: [] for k in CRIT_KEYS}
            for i in range(num_runs):
                is_sample = (si == 0 and i == min(4, num_runs - 1))

                # Senaryo payından her koli tipinin mutlak talebini türet (her koşu için taze)
                total_pay = sum(paylar) or 1
                box_types = []
                for b, pay in zip(box_type_config, paylar):
                    demand = int(round(target_boxes * pay / total_pay))
                    if demand > 0:
                        box_types.append({"ad": b["ad"], "demand": demand,
                                          "int_range": b["int_range"], "qty_range": b["qty_range"]})

                sim = AidSimulation(
                    distance=distance, shift=shift, box_types=box_types,
                    speed_range=speed_range,
                    breakdown_dur_range=breakdown_dur_range, breakdown_int_range=breakdown_int_range,
                    accident_prob_range=accident_prob_range,
                    enable_logging=is_sample
                )
                sim.run()
                if is_sample:
                    sample_logs = sim.logs

                m = hesapla_metrikler(sim, distance, shift, cost_params)
                for k in CRIT_KEYS:
                    acc[k].append(m[k])

                done += 1
                progress_bar.progress(done / total_iter)

            row = {"senaryo": sname}
            for k in CRIT_KEYS:
                row[k] = float(np.mean(acc[k]))
            scenario_rows.append(row)

        progress_bar.empty()

    # Normalize (0–100, yüksek = daha iyi)
    scenario_rows = normalize_skorlar(scenario_rows, CRIT_KEYS)

    # En iyi senaryo (ortalama skor)
    for r in scenario_rows:
        r["mean_score"] = float(np.mean([r["scores"][k] for k in CRIT_KEYS]))
    best = max(scenario_rows, key=lambda r: r["mean_score"])

    st.success(
        f"### Karar Destek Özeti\n\n"
        f"**Senaryo:** {target_boxes:,} koli, {shift_label}, {distance} km, {len(senaryolar)} dağılım karşılaştırıldı. "
        f"Her dağılım için {num_runs} replikasyon.\n\n"
        f"**Çıkarım:** Beş kriterin ortalama skoruna göre en dengeli dağılım **{best['senaryo']}** "
        f"(ortalama skor {best['mean_score']:.0f}/100). Radar dışa doğru genişledikçe performans iyileşir."
    )

    # ---------------------------------------------------------
    # ÖRÜMCEK AĞI (RADAR) GRAFİĞİ
    # ---------------------------------------------------------
    st.write("---")
    st.header("Dağılım Senaryolarının Karar Kriterleri Radarı")
    st.caption("Skorlar senaryolar arası göreli (0–100, dışa doğru = daha iyi). Mutlak değerler aşağıdaki tabloda.")

    fig_radar = go.Figure()
    for r in scenario_rows:
        vals = [r["scores"][k] for k in CRIT_KEYS]
        fig_radar.add_trace(go.Scatterpolar(
            r=vals + [vals[0]],
            theta=CRIT_LABELS + [CRIT_LABELS[0]],
            fill='toself',
            name=r["senaryo"]
        ))
    fig_radar.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        showlegend=True, height=520
    )
    st.plotly_chart(fig_radar, use_container_width=True)

    # ---------------------------------------------------------
    # HAM METRİK TABLOSU
    # ---------------------------------------------------------
    st.subheader("Senaryo başına ortalama ham metrikler")
    df_raw = pd.DataFrame([{
        "Senaryo": r["senaryo"],
        "Yanıt hızı (saat)": round(r["time"], 1),
        "Maliyet": round(r["cost"]),
        "Kesinti indeksi": round(r["disruption"], 2),
        "İsraf (koli)": round(r["waste"]),
        "Kritik kapsama (saat)": round(r["critical"], 1),
        "Ortalama skor": round(r["mean_score"], 1),
    } for r in scenario_rows])
    st.dataframe(df_raw, use_container_width=True)

    # Dağılım senaryosuna göre tamamlanma süresi
    fig_time = px.bar(
        df_raw, x="Senaryo", y="Yanıt hızı (saat)",
        title="Dağılım senaryosuna göre ortalama tamamlanma süresi"
    )
    st.plotly_chart(fig_time, use_container_width=True)

    # ---------------------------------------------------------
    # ÖRNEK OLAY TABLOSU
    # ---------------------------------------------------------
    st.write("---")
    st.subheader("Örnek olay tablosu (ilk dağılım senaryosundan bir replikasyon)")
    if sample_logs:
        st.dataframe(pd.DataFrame(sample_logs), use_container_width=True)
    else:
        st.info("Bu iterasyon için olay günlüğü bulunamadı.")
