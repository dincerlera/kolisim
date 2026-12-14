"""
Genel tedarikçi yardım kolisi modeli (SimPy).

Herhangi bir özel sektör tedarikçisinin kendi kapasitesiyle (üretim hattı, vardiya,
tır filosu, içerik tedarikçileri) belirli bir koli talebini ne sürede ve ne ölçüde
karşılayabildiğini tek bir koşuda simüle eder. Arayüzden bağımsızdır; kolisim.py
tarafından çağrılır ve doğrudan test edilebilir.

Deterministik girdiler: koli talebi (tip bazında), üretim sırası, saatlik kapasite,
vardiya sayısı, tır sayısı ve kapasitesi, yükleme rampası, mesafe.
Stokastik süreçler: içerik tedarik aralığı ve miktarı, tesis arıza/bakım duruşları,
tır hızı ve tır kazası.
"""
import math
import random

import simpy


def ihtiyac_hesapla(nufus, gun, hane_buyuklugu, bebek_orani_yuzde, koli_tipleri):
    """Etkilenen kişi sayısı ve destek süresinden koli tipi bazında ihtiyacı hesaplar.

    koli_tipleri öğesi: {"ad", "hedef", "birim_per_koli", "kapsama_gun", ["katsayi"]}
    katsayi: afet türüne göre çarpan (0 = bu afette gerekmez); verilmezse 1.
    Dönüş: her tip için {"ad", "birim", "tur", "koli"}; tur = dağıtım turu sayısı.
    """
    birimler = {
        "Kişi": nufus,
        "Hane": math.ceil(nufus / hane_buyuklugu),
        "Bebek (0–23 ay)": math.ceil(nufus * bebek_orani_yuzde / 100.0),
    }
    sonuc = []
    for k in koli_tipleri:
        birim = birimler.get(k["hedef"], nufus)
        kap = int(k["kapsama_gun"] or 0)
        tur = 1 if kap <= 0 else math.ceil(gun / kap)
        kats = float(k.get("katsayi", 1))
        koli_per_tur = math.ceil(kats * birim / max(1, k["birim_per_koli"]))
        sonuc.append({"ad": k["ad"], "birim": birim, "tur": tur,
                      "koli_per_tur": koli_per_tur, "koli": koli_per_tur * tur, "katsayi": kats,
                      "kapsama_gun": kap})
    return sonuc


def kumulatif_ihtiyac(ihtiyac_satiri, gun_index):
    """Bir koli tipinin gun_index. günün sonuna kadar dağıtılmış olması gereken koli sayısı."""
    kap = ihtiyac_satiri["kapsama_gun"]
    if kap <= 0:
        return ihtiyac_satiri["koli"]
    tur = min(ihtiyac_satiri["tur"], gun_index // kap + 1)
    return ihtiyac_satiri["koli_per_tur"] * tur


class AidSimulation:
    VARDIYA_SAAT = 8   # her vardiya 8 saat; gün 3 vardiyaya bölünür (00–08, 08–16, 16–24)

    def __init__(self, box_types, distance,
                 hourly_capacity, shifts, shift_efficiency,
                 fleet_size, tir_capacity, docks_per_hour,
                 speed_range, breakdown_dur_range, breakdown_int_range, accident_prob_range,
                 production_mode="sirali", max_days=730, seed=None, enable_logging=False):
        """
        box_types: ÜRETİM SIRASINA GÖRE dizilmiş liste; öğe {"ad", "demand", "int_range", "qty_range"}
        shift_efficiency: vardiya başına verim çarpanı listesi, ör. [1.0, 0.8, 0.7]
        production_mode: "sirali" (katı öncelik) veya "payli" (kalan talebe orantılı)
        """
        self.rng = random.Random(seed)
        self.env = simpy.Environment()

        self.box_types = [dict(bt) for bt in box_types if bt["demand"] > 0]
        for bt in self.box_types:
            bt["stock"] = simpy.Container(self.env, init=0, capacity=float("inf"))
            bt["finished"] = simpy.Container(self.env, init=0, capacity=float("inf"))
            bt["produced"] = 0
            bt["shipped"] = 0
            bt["delivered"] = 0
            bt["completion_time"] = None

        self.target_boxes = sum(bt["demand"] for bt in self.box_types)
        self.distance = distance

        self.hourly_capacity = hourly_capacity
        self.shifts = shifts
        self.shift_efficiency = list(shift_efficiency) + [1.0] * 3
        self.production_mode = production_mode

        self.fleet_size = fleet_size
        self.trucks_available = fleet_size
        self.tir_capacity = tir_capacity
        self.docks_per_hour = docks_per_hour
        self.speed_range = speed_range
        self.breakdown_dur_range = breakdown_dur_range
        self.breakdown_int_range = breakdown_int_range
        self.accident_rate = self.rng.uniform(*accident_prob_range) / 100.0

        self.max_hours = max_days * 24
        self.done = False
        self.completion_event = self.env.event()
        self.is_under_maintenance = False

        self.total_shipped = 0
        self.total_delivered = 0
        self.total_produced = 0
        self.accident_count = 0
        self.total_maintenance_time = 0.0
        self.tir_trips = 0

        self.daily = []        # gün sonu kümülatif teslimat anlık görüntüleri
        self.enable_logging = enable_logging
        self.logs = []

    # ------------------------------------------------------------------
    def log_event(self, event_type, details):
        if self.enable_logging:
            self.logs.append({"Saat": round(self.env.now, 2), "Gün": int(self.env.now // 24) + 1,
                              "Olay": event_type, "Detay": details,
                              "Ulaşan Toplam Koli": self.total_delivered})

    def daily_capacity(self):
        return sum(self.hourly_capacity * self.VARDIYA_SAAT * self.shift_efficiency[i]
                   for i in range(self.shifts))

    # ------------------------------------------------------------------
    def supplier_process(self, bt):
        initial = int(self.rng.uniform(*bt["qty_range"]))
        yield bt["stock"].put(initial)
        self.log_event(f"İlk Tedarik ({bt['ad']})", f"{initial} koli eşdeğeri içerik stoka girdi.")
        while not self.done:
            yield self.env.timeout(self.rng.uniform(*bt["int_range"]))
            qty = int(self.rng.uniform(*bt["qty_range"]))
            yield bt["stock"].put(qty)
            self.log_event(f"Tedarik ({bt['ad']})", f"{qty} adet stoka girdi. (Mevcut: {bt['stock'].level:.0f})")

    def maintenance_process(self):
        while not self.done:
            interval = max(0.1, self.rng.uniform(*self.breakdown_int_range))
            yield self.env.timeout(interval)
            dur_h = self.rng.uniform(*self.breakdown_dur_range) / 60.0
            self.is_under_maintenance = True
            self.total_maintenance_time += dur_h
            self.log_event("Üretim Duruşu", f"Arıza/Bakım başladı. ({dur_h * 60:.0f} dk)")
            yield self.env.timeout(dur_h)
            self.is_under_maintenance = False
            self.log_event("Üretim Başladı", "Arıza/Bakım tamamlandı.")

    def _outstanding(self, bt):
        # Kazada shipped düştüğü için bu değer artar -> kayıp koli yeniden üretilir.
        return bt["demand"] - bt["shipped"] - bt["finished"].level

    def _allocate(self, capacity):
        """Saatlik kapasiteyi koli tiplerine paylaştırır: {bt_index: miktar}."""
        alloc = {}
        if self.production_mode == "sirali":
            # Katı öncelik: kapasite listedeki sıraya göre dağıtılır; kullanılmayan pay sıradakine geçer.
            for i, bt in enumerate(self.box_types):
                if capacity <= 0:
                    break
                amt = int(min(capacity, bt["stock"].level, self._outstanding(bt)))
                if amt > 0:
                    alloc[i] = amt
                    capacity -= amt
            return alloc
        # Paylı: kapasite kalan taleple orantılı bölünür; artan pay diğer tiplere yeniden dağıtılır.
        for _ in range(4):
            limits = {i: int(min(bt["stock"].level, self._outstanding(bt))) - alloc.get(i, 0)
                      for i, bt in enumerate(self.box_types)}
            limits = {i: v for i, v in limits.items() if v > 0}
            if capacity <= 0 or not limits:
                break
            weight = {i: max(1, self._outstanding(self.box_types[i])) for i in limits}
            wsum = sum(weight.values())
            used = 0
            for i, lim in limits.items():
                amt = min(lim, int(capacity * weight[i] / wsum))
                if amt > 0:
                    alloc[i] = alloc.get(i, 0) + amt
                    used += amt
            if used == 0:   # yuvarlama kırıntısı: ilk uygun tipe ver
                i = next(iter(limits))
                amt = min(limits[i], capacity)
                alloc[i] = alloc.get(i, 0) + amt
                used = amt
            capacity -= used
        return alloc

    def production_process(self):
        while not self.done:
            hour_of_day = int(self.env.now) % 24
            shift_idx = hour_of_day // self.VARDIYA_SAAT
            if shift_idx < self.shifts and not self.is_under_maintenance:
                cap = int(self.hourly_capacity * self.shift_efficiency[shift_idx])
                for i, amt in self._allocate(cap).items():
                    bt = self.box_types[i]
                    # Önce bitmiş havuza ekle, sonra hammaddeyi tüket (aşırı üretim yarışını önler).
                    yield bt["finished"].put(amt)
                    yield bt["stock"].get(amt)
                    bt["produced"] += amt
                    self.total_produced += amt
                    self.log_event(f"Üretim ({bt['ad']})", f"{amt} {bt['ad']} kolisi üretildi.")
            yield self.env.timeout(1)

    def logistics_process(self):
        while not self.done:
            # Her tır TEK koli tipi taşır ve yalnızca DOLU kalkar; bir tipin kalan talebi bir tırdan
            # azsa o tipin son partisi kısmi yüklenir. Saatte en fazla docks_per_hour tır yüklenir
            # ve yalnızca depoda bekleyen (dönmüş) tırlar kullanılabilir.
            for _ in range(self.docks_per_hour):
                if self.trucks_available <= 0:
                    break
                candidates = []
                for bt in self.box_types:
                    remaining = bt["demand"] - bt["shipped"]
                    if remaining <= 0:
                        continue
                    lvl = bt["finished"].level
                    if lvl >= self.tir_capacity:
                        candidates.append((bt, self.tir_capacity))
                    elif lvl >= remaining:
                        candidates.append((bt, int(remaining)))
                if not candidates:
                    break
                # Tam yük önceliklidir; eşitlikte üretim sırası belirler (max ilk en büyüğü döndürür).
                bt, load = max(candidates, key=lambda c: c[1])
                bt["shipped"] += load
                self.total_shipped += load
                self.tir_trips += 1
                self.trucks_available -= 1
                yield bt["finished"].get(load)
                self.env.process(self.vehicle_delivery(load, bt))
            yield self.env.timeout(1)

    def vehicle_delivery(self, amount, bt):
        speed = self.rng.uniform(*self.speed_range)
        travel = self.distance / speed
        self.log_event("Sevkiyat Çıkışı", f"{amount} {bt['ad']} kolisi yüklü tır yola çıktı ({speed:.0f} km/sa).")
        if self.rng.random() < self.accident_rate:
            yield self.env.timeout(travel / 2)
            self.accident_count += 1
            bt["shipped"] -= amount
            self.total_shipped -= amount
            self.log_event("Kaza/İptal", f"Tır kaza yaptı; {amount} {bt['ad']} kolisi kayıp (yeniden üretilecek).")
            yield self.env.timeout(travel / 2)        # tır depoya geri döner
        else:
            yield self.env.timeout(travel)
            bt["delivered"] += amount
            self.total_delivered += amount
            if bt["completion_time"] is None and bt["delivered"] >= bt["demand"]:
                bt["completion_time"] = self.env.now
            self.log_event("Teslimat", f"{amount} {bt['ad']} kolisi ulaştı.")
            if self.total_delivered >= self.target_boxes and not self.completion_event.triggered:
                self.done = True
                self.completion_event.succeed()
            yield self.env.timeout(travel)            # boş dönüş
        self.trucks_available += 1

    def snapshot_process(self):
        while True:
            yield self.env.timeout(24)
            self.daily.append({"gun": int(self.env.now // 24),
                               **{bt["ad"]: bt["delivered"] for bt in self.box_types},
                               "Toplam": self.total_delivered,
                               "Üretilen": self.total_produced})

    # ------------------------------------------------------------------
    def run(self):
        if self.target_boxes <= 0:
            return self
        for bt in self.box_types:
            self.env.process(self.supplier_process(bt))
        self.env.process(self.maintenance_process())
        self.env.process(self.production_process())
        self.env.process(self.logistics_process())
        self.env.process(self.snapshot_process())
        self.env.run(until=self.env.any_of([self.completion_event, self.env.timeout(self.max_hours)]))
        self.done = True
        # Son (kısmi) günü de kaydet
        self.daily.append({"gun": math.ceil(self.env.now / 24),
                           **{bt["ad"]: bt["delivered"] for bt in self.box_types},
                           "Toplam": self.total_delivered, "Üretilen": self.total_produced})
        return self

    @property
    def completed(self):
        return self.completion_event.triggered

    def delivered_by_day(self, day):
        """day. günün sonuna kadar tip bazında teslim edilen koli (gün > simülasyon -> son değer)."""
        rows = [r for r in self.daily if r["gun"] <= day]
        if not rows:
            return {bt["ad"]: 0 for bt in self.box_types}
        r = rows[-1]
        return {bt["ad"]: r[bt["ad"]] for bt in self.box_types}
