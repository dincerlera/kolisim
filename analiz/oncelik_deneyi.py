"""
oncelik_deneyi.py — Tez Bölüm 4.8.3: üretim öncelik sırasının kritik kapsamaya etkisi.

kolisim.py'de saatlik üretim kapasitesi koli tipleri listesindeki sırayla paylaştırılır
(Temel Gıda -> Hijyen -> Bebek/Bakım -> Diğer). Bu betik aynı 15 senaryoyu, yalnızca liste
sırası Bebek/Bakım -> Temel Gıda -> Hijyen -> Diğer olacak biçimde değiştirerek koşturur
ve iki sıralamada tamamlanma süresi ile kritik kapsama ortalamalarını karşılaştırır.
Her senaryo/sıra çifti için 100 replikasyon; aynı tohumlar (ortak rastgele sayılar) kullanılır.
Ek deney: bebek/bakım içerik stoğuna operasyon başında fazladan 8.000 adet (bir ortalama
tedarik partisi) eklendiğinde tamamlanma süresindeki değişim (S9, S5, S12; 200 replikasyon).
Çıktı: sonuclar_oncelik.json
"""
import json
import random

import numpy as np

from kolisim_core import AidSimulation
from saglamlik_analizi import BOX_DEFAULTS, SCEN, TARGET, DISTANCE, SHIFT, SPEED, ACC, BRK_INT, BRK_DUR

ORDERS = {"mevcut_GHBD": [0, 1, 2, 3], "bebek_oncelikli_BGHD": [2, 0, 1, 3]}
N_REP = 100


def run(paylar, order, seed):
    random.seed(seed)
    out = []
    for _ in range(N_REP):
        bts = []
        for idx in order:
            b, pay = BOX_DEFAULTS[idx], paylar[idx]
            d = int(round(TARGET * pay / sum(paylar)))
            if d > 0:
                bts.append({"ad": b["ad"], "demand": d,
                            "int_range": b["int_range"], "qty_range": b["qty_range"]})
        sim = AidSimulation(DISTANCE, SHIFT, bts, SPEED, BRK_DUR, BRK_INT, ACC)
        sim.run()
        crit = None
        for bt in sim.box_types:
            if "Bebek" in bt["ad"]:
                crit = bt["completion_time"]
        if crit is None:
            crit = max(bt["completion_time"] for bt in sim.box_types)
        out.append((sim.env.now, crit))
    a = np.array(out)
    return {"time": float(a[:, 0].mean()), "critical": float(a[:, 1].mean()),
            "critical_sd": float(a[:, 1].std(ddof=1))}


class EkStokluSimulasyon(AidSimulation):
    """Bebek/bakım tipine başlangıçta fazladan 8.000 adet içerik stoğu verir."""
    def supplier_process(self, bt):
        if "Bebek" in bt["ad"]:
            yield bt["stock"].put(8000)
        yield from super().supplier_process(bt)


def ek_stok_deneyi(paylar, seed, n=200):
    out = {}
    for name, cls in [("mevcut", AidSimulation), ("ek_8000", EkStokluSimulasyon)]:
        random.seed(seed)
        t = []
        for _ in range(n):
            bts = [{"ad": b["ad"], "demand": int(round(TARGET * p / sum(paylar))),
                    "int_range": b["int_range"], "qty_range": b["qty_range"]}
                   for b, p in zip(BOX_DEFAULTS, paylar) if p > 0]
            sim = cls(DISTANCE, SHIFT, bts, SPEED, BRK_DUR, BRK_INT, ACC)
            sim.run()
            t.append(sim.env.now)
        out[name] = float(np.mean(t))
    out["kazanc_saat"] = out["mevcut"] - out["ek_8000"]
    return out


def main():
    res = {}
    for i, (sid, paylar) in enumerate(SCEN):
        res[sid] = {name: run(paylar, order, 777 + i) for name, order in ORDERS.items()}
        print(sid, {k: (round(v["time"], 1), round(v["critical"], 1)) for k, v in res[sid].items()})
    scen = dict(SCEN)
    res["ek_stok"] = {sid: ek_stok_deneyi(scen[sid], 11) for sid in ["S9", "S5", "S12"]}
    print("ek stok:", res["ek_stok"])
    json.dump(res, open("sonuclar_oncelik.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
