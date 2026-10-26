"""kolisim_core.py — kolisim.py'deki AidSimulation sınıfı ve metrik/normalizasyon
fonksiyonlarının Streamlit'ten bağımsız, birebir kopyası (tezdeki sağlamlık analizleri için)."""
import simpy
import random
import numpy as np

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

