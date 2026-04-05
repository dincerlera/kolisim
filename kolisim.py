import streamlit as st
import simpy
import random
import pandas as pd

# ---------------------------------------------------------
# SİMÜLASYON SINIFI VE FONKSİYONLARI
# ---------------------------------------------------------
class AidSimulation:
    def __init__(self, target_boxes, distance, prod_range, supply_time_range, supply_qty_range):
        self.env = simpy.Environment()
        self.raw_materials = simpy.Container(self.env, init=0, capacity=float('inf'))
        self.finished_goods = simpy.Container(self.env, init=0, capacity=float('inf'))
        
        # Kullanıcıdan alınan uniform dağılım sınırları
        self.target_boxes = target_boxes
        self.distance = distance
        self.prod_range = prod_range
        self.supply_time_range = supply_time_range
        self.supply_qty_range = supply_qty_range
        
        # Simülasyon takip değişkenleri
        self.total_shipped = 0
        self.total_delivered = 0
        self.logs = []
        self.delivery_times = []
        self.completion_event = self.env.event()

    def log_event(self, time, event_type, details):
        """Gerçekleşen olayları ön yüzde göstermek için kaydeder."""
        self.logs.append({
            "Saat": round(time, 2),
            "Olay": event_type,
            "Detay": details,
            "Ulaşan Toplam Koli": self.total_delivered
        })

    def supplier_process(self):
        """Koli içeriklerinin tesise gelişini simüle eder."""
        # İlk gün üretim için hazır malzeme olması adına başta bir miktar malzeme eklenir
        initial_supply = int(random.uniform(*self.supply_qty_range))
        yield self.raw_materials.put(initial_supply)
        self.log_event(self.env.now, "İlk Tedarik", f"{initial_supply} adet içerik stoka girdi.")

        while self.total_shipped < self.target_boxes:
            # Uniform dağılım ile tedarik süresi belirlenir
            supply_interval = random.uniform(*self.supply_time_range)
            yield self.env.timeout(supply_interval)
            
            # Uniform dağılım ile gelecek içerik miktarı belirlenir
            supply_qty = int(random.uniform(*self.supply_qty_range))
            yield self.raw_materials.put(supply_qty)
            self.log_event(self.env.now, "Tedarik", f"{supply_qty} adet içerik stoka girdi. (Mevcut: {self.raw_materials.level})")

    def production_process(self):
        """Hammaddeyi bitmiş koliye dönüştüren üretim sürecini simüle eder."""
        while self.total_shipped < self.target_boxes:
            # Her saat başı üretim yapılır
            yield self.env.timeout(1)
            
            # Uniform dağılım ile o saatteki üretim kapasitesi belirlenir
            current_capacity = int(random.uniform(*self.prod_range))
            
            if self.raw_materials.level > 0:
                # Hammadde yettiği kadar veya kapasite kadar üretim yapılır
                production_amount = min(current_capacity, self.raw_materials.level)
                
                # Hedeflenen sayıya ulaşıldıysa fazladan üretimi durdur
                remaining_target = self.target_boxes - self.finished_goods.level - self.total_shipped
                if remaining_target <= 0:
                    continue
                    
                production_amount = min(production_amount, remaining_target)
                
                if production_amount > 0:
                    yield self.raw_materials.get(production_amount)
                    yield self.finished_goods.put(production_amount)
                    self.log_event(self.env.now, "Üretim", f"{production_amount} koli üretildi. (Depodaki koli: {self.finished_goods.level})")

    def logistics_process(self):
        """Üretilen kolilerin tırlara yüklenip yola çıkmasını simüle eder."""
        truck_capacity = 1500
        while self.total_shipped < self.target_boxes:
            # Saatte maksimum 1 tır çıkabilir
            yield self.env.timeout(1)
            
            remaining_to_ship = self.target_boxes - self.total_shipped
            if remaining_to_ship <= 0:
                break
                
            # Gönderilecek miktar tır kapasitesi veya kalan ihtiyaç kadardır
            amount_to_load = min(truck_capacity, remaining_to_ship)
            
            # Depoda yeterli ürün varsa tır yola çıkar
            if self.finished_goods.level >= amount_to_load:
                yield self.finished_goods.get(amount_to_load)
                self.total_shipped += amount_to_load
                self.env.process(self.truck_delivery(amount_to_load))

    def truck_delivery(self, amount):
        """Tırın hedef noktaya olan seyahatini ve teslimatını simüle eder."""
        # Seyahat süresi hesaplanır (Hız sabit: 70 km/saat)
        travel_time = self.distance / 70.0
        self.log_event(self.env.now, "Sevkiyat Çıkışı", f"{amount} koli yüklü tır yola çıktı. (Toplam Sevk: {self.total_shipped})")
        
        # Yolculuk süresi kadar bekleme
        yield self.env.timeout(travel_time)
        
        # Hedefe varış
        self.total_delivered += amount
        self.delivery_times.append({"Saat": self.env.now, "Teslim Edilen": self.total_delivered})
        self.log_event(self.env.now, "Teslimat", f"1 tır hedefe ulaştı. Getirdiği koli: {amount}")
        
        # Tüm hedefe ulaşıldıysa simülasyonu bitir
        if self.total_delivered >= self.target_boxes:
            if not self.completion_event.triggered:
                self.completion_event.succeed()

    def run(self):
        """Tüm süreçleri başlatır ve simülasyonu çalıştırır."""
        self.env.process(self.supplier_process())
        self.env.process(self.production_process())
        self.env.process(self.logistics_process())
        
        # Simülasyon tamamlanana kadar veya maksimum güvenlik süresine (ör. 10000 saat) kadar çalıştır
        self.env.run(until=self.completion_event)
        return self.logs, self.delivery_times, self.env.now

# ---------------------------------------------------------
# STREAMLIT ÖN YÜZ (ARAYÜZ)
# ---------------------------------------------------------
st.set_page_config(page_title="Yardım Kolisi Lojistik Simülasyonu", layout="wide")
st.title("Yardım Kolisi Üretim ve Lojistik Simülasyonu")
st.markdown("Bu uygulama, belirlenen senaryo ve dağılımlara göre yardım kolilerinin tedarik, üretim ve teslimat süreçlerini simüle eder.")

# Sidebar (Sol Panel) - Girdiler
st.sidebar.header("Uniform Dağılım Parametreleri")

target_boxes_range = st.sidebar.slider(
    "Gereken Yardım Kolisi Sayısı",
    min_value=10000, max_value=200000, value=(50000, 100000), step=1000,
    help="İhtiyaç duyulan toplam koli sayısının seçileceği aralık (Uniform Dağılım)."
)

distance_range = st.sidebar.slider(
    "Mesafe (km)",
    min_value=50, max_value=750, value=(200, 400), step=10,
    help="Teslimat noktasının uzaklık aralığı (Uniform Dağılım)."
)

prod_capacity_range = st.sidebar.slider(
    "Saatlik Üretim Kapasitesi",
    min_value=350, max_value=1500, value=(800, 1200), step=50,
    help="Her saat üretilebilecek minimum ve maksimum koli sayısı (Uniform Dağılım)."
)

supply_time_range = st.sidebar.slider(
    "Koli İçerik Temin Süresi (Saat)",
    min_value=24, max_value=72, value=(24, 48), step=1,
    help="Yeni hammaddenin tesise gelmesi için gereken süre aralığı (Uniform Dağılım)."
)

supply_qty_range = st.sidebar.slider(
    "Koli İçeriği Temin Miktarı",
    min_value=10000, max_value=200000, value=(20000, 50000), step=1000,
    help="Her tedarik seferinde tesise ulaşacak malzeme miktarı aralığı (Uniform Dağılım)."
)

if st.sidebar.button("Simülasyonu Çalıştır", type="primary"):
    with st.spinner("Simülasyon yürütülüyor..."):
        
        # Sınırlar içinden tekil bir senaryo (hedef koli ve mesafe) için random number generation
        target_boxes = int(random.uniform(target_boxes_range[0], target_boxes_range[1]))
        distance = random.uniform(distance_range[0], distance_range[1])
        
        # Simülasyon nesnesini başlat
        sim = AidSimulation(
            target_boxes=target_boxes,
            distance=distance,
            prod_range=prod_capacity_range,
            supply_time_range=supply_time_range,
            supply_qty_range=supply_qty_range
        )
        
        # Simülasyonu çalıştır ve verileri al
        logs, delivery_times, total_time = sim.run()
        
        # Olay kayıtlarını Pandas DataFrame'e çevir
        df_logs = pd.DataFrame(logs)
        df_deliveries = pd.DataFrame(delivery_times)
        
        # ---------------------------------------------------------
        # SONUÇLARIN GÖSTERİMİ
        # ---------------------------------------------------------
        st.success(f"Simülasyon başarıyla tamamlandı! Toplam Süre: {total_time:.2f} Saat (Yaklaşık {total_time/24:.1f} Gün)")
        
        col1, col2, col3 = st.columns(3)
        col1.metric("Hedeflenen Koli", f"{target_boxes:,}")
        col2.metric("Mesafe", f"{distance:.0f} km")
        col3.metric("Ulaşan Toplam Koli", f"{sim.total_delivered:,}")

        st.subheader("Teslimat İlerleme Grafiği")
        if not df_deliveries.empty:
            df_chart = df_deliveries.set_index("Saat")
            st.line_chart(df_chart["Teslim Edilen"])
        else:
            st.info("Gösterilecek teslimat verisi bulunamadı.")

        st.subheader("Simülasyon Olay Kayıtları (Tablo)")
        st.dataframe(df_logs, use_container_width=True)