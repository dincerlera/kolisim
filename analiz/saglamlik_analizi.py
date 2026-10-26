"""
saglamlik_analizi.py — Tez Bölüm 4.8 (Sonuçların Sağlamlığı) ve Ek B için ek deneyler.

kolisim.py'deki modelin (kolisim_core.py) Streamlit arayüzü olmadan, Bölüm 3.9'daki
sabit parametrelerle koşturulması:
  1) 15 dağılım senaryosu x 100 replikasyonluk tam deney R kez (bağımsız tohumlarla)
     tekrarlanır -> her tekrarda 5 kriter normalize edilir, ortalama skor ve sıra bulunur.
  2) Replikasyon düzeyinde standart sapma ve %95 güven aralığı (t dağılımı) hesaplanır.
  3) İşçilik birim maliyeti duyarlılığı (100.000 / 216.000 / 300.000 TL) aynı koşular
     üzerinden yeniden hesaplanır.
  4) Ağırlık duyarlılığı: Dirichlet(1,...,1) ile 10.000 rastgele ağırlık vektörü.
Çıktı: sonuclar_saglamlik.json
Kullanım: python3 saglamlik_analizi.py [R]   (varsayılan R = 20)
"""
import json
import random
import sys
import time
from math import sqrt
from multiprocessing import Pool

import numpy as np

from kolisim_core import AidSimulation, normalize_skorlar

TARGET = 80000
DISTANCE = 300
SHIFT = 1
N_REP = 100
SPEED = (60, 80)
ACC = (1.0, 2.0)
BRK_INT = (12, 18)
BRK_DUR = (0, 30)
BOX_DEFAULTS = [
    {"ad": "Temel Gıda", "int_range": (12, 24), "qty_range": (15000, 40000)},
    {"ad": "Hijyen", "int_range": (24, 48), "qty_range": (8000, 20000)},
    {"ad": "Bebek / Bakım", "int_range": (48, 96), "qty_range": (4000, 12000)},
    {"ad": "Diğer (Su/Battaniye)", "int_range": (36, 72), "qty_range": (6000, 15000)},
]
SCEN = [
    ("S1", (50, 20, 15, 15)), ("S2", (25, 25, 25, 25)), ("S3", (70, 10, 10, 10)),
    ("S4", (10, 70, 10, 10)), ("S5", (10, 10, 70, 10)), ("S6", (10, 10, 10, 70)),
    ("S7", (100, 0, 0, 0)), ("S8", (0, 100, 0, 0)), ("S9", (0, 0, 100, 0)),
    ("S10", (0, 0, 0, 100)), ("S11", (50, 50, 0, 0)), ("S12", (0, 0, 50, 50)),
    ("S13", (40, 15, 10, 35)), ("S14", (35, 30, 20, 15)), ("S15", (30, 15, 15, 40)),
]
KEYS = ["time", "cost", "disruption", "waste", "critical"]
LABOR = {"dusuk": 100000, "baz": 216000, "yuksek": 300000}
BOX_UNIT, KM_UNIT = 15, 50


def one_run(paylar):
    box_types = []
    tot = sum(paylar)
    for b, pay in zip(BOX_DEFAULTS, paylar):
        d = int(round(TARGET * pay / tot))
        if d > 0:
            box_types.append({"ad": b["ad"], "demand": d,
                              "int_range": b["int_range"], "qty_range": b["qty_range"]})
    sim = AidSimulation(distance=DISTANCE, shift=SHIFT, box_types=box_types,
                        speed_range=SPEED, breakdown_dur_range=BRK_DUR,
                        breakdown_int_range=BRK_INT, accident_prob_range=ACC)
    sim.run()
    crit = None
    for bt in sim.box_types:
        if "Bebek" in bt["ad"]:
            crit = bt["completion_time"]
            break
    if crit is None:
        comps = [bt["completion_time"] for bt in sim.box_types if bt["completion_time"] is not None]
        crit = max(comps) if comps else sim.env.now
    days = sim.env.now / 24.0
    base = {
        "time": sim.env.now,
        "disruption": sim.accident_count + sim.total_maintenance_time / 24.0,
        "waste": max(0, sim.total_produced - sim.target_boxes),
        "critical": crit,
    }
    fixed = sim.tir_trips * DISTANCE * KM_UNIT + sim.total_produced * BOX_UNIT
    for k, v in LABOR.items():
        base["cost_" + k] = days * v + fixed
    base["cost"] = base["cost_baz"]
    return base


def one_experiment(seed):
    random.seed(seed)
    out = {}
    for sid, paylar in SCEN:
        out[sid] = [one_run(paylar) for _ in range(N_REP)]
    return out


def score_table(exp, cost_key="cost"):
    rows = []
    for sid, _ in SCEN:
        reps = exp[sid]
        r = {"senaryo": sid}
        for k in KEYS:
            kk = cost_key if k == "cost" else k
            r[k] = float(np.mean([x[kk] for x in reps]))
        rows.append(r)
    rows = normalize_skorlar(rows, KEYS)
    for r in rows:
        r["mean_score"] = float(np.mean([r["scores"][k] for k in KEYS]))
    order = sorted(rows, key=lambda r: -r["mean_score"])
    for i, r in enumerate(order):
        r["rank"] = i + 1
    return rows


def main():
    R = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    seeds = [20260000 + i for i in range(R)]
    t0 = time.time()
    with Pool() as p:
        exps = p.map(one_experiment, seeds)
    print(f"{R} deney tamamlandı: {time.time()-t0:.1f} sn")

    res = {"R": R, "N_REP": N_REP, "seeds": seeds, "repeats": [], "ci": {}, "labor": {}, "weights": {}}

    # 1) Sıra kararlılığı
    for e in exps:
        rows = score_table(e)
        res["repeats"].append({r["senaryo"]: {"mean_score": r["mean_score"], "rank": r["rank"],
                                               **{k: r[k] for k in KEYS},
                                               "scores": r["scores"]} for r in rows})

    # 2) Replikasyon düzeyi GA (ilk deney, 100 replikasyon)
    T975 = 1.984  # t_{0.975, 99}
    e0 = exps[0]
    for sid, _ in SCEN:
        d = {}
        for k in KEYS + ["cost"]:
            v = np.array([x[k] for x in e0[sid]], dtype=float)
            d[k] = {"mean": float(v.mean()), "sd": float(v.std(ddof=1)),
                    "hw95": float(T975 * v.std(ddof=1) / sqrt(len(v)))}
        res["ci"][sid] = d

    # 3) İşçilik duyarlılığı (her deney için sıra)
    for lk in LABOR:
        ranks = []
        for e in exps:
            rows = score_table(e, cost_key="cost_" + lk)
            ranks.append({r["senaryo"]: r["rank"] for r in rows})
        res["labor"][lk] = ranks

    # 4) Ağırlık duyarlılığı (ilk deneyin normalize skorları üzerinden)
    rng = np.random.default_rng(7)
    W = rng.dirichlet(np.ones(len(KEYS)), size=10000)
    rows0 = score_table(exps[0])
    S = np.array([[r["scores"][k] for k in KEYS] for r in rows0])  # 15 x 5
    tot = W @ S.T  # 10000 x 15
    best = tot.argmax(axis=1)
    ids = [r["senaryo"] for r in rows0]
    cnt = {sid: int((best == i).sum()) for i, sid in enumerate(ids)}
    top3 = {sid: 0 for sid in ids}
    for row in tot:
        for i in np.argsort(-row)[:3]:
            top3[ids[i]] += 1
    worst = tot.argmin(axis=1)
    cnt_worst = {sid: int((worst == i).sum()) for i, sid in enumerate(ids)}
    res["weights"] = {"n": int(len(W)), "first": cnt, "top3": top3, "last": cnt_worst}

    # 5) Birleştirilmiş (R x 100 replikasyon) istatistikler ve tek yönlü ANOVA
    from scipy import stats
    pooled = {sid: [x for e in exps for x in e[sid]] for sid, _ in SCEN}
    res["pooled"] = {}
    for sid, _ in SCEN:
        d = {}
        for k in KEYS:
            v = np.array([x[k] for x in pooled[sid]], dtype=float)
            n = len(v)
            d[k] = {"mean": float(v.mean()), "sd": float(v.std(ddof=1)),
                    "hw95": float(stats.t.ppf(0.975, n - 1) * v.std(ddof=1) / sqrt(n)), "n": n}
        res["pooled"][sid] = d
    floor = [sid for sid, _ in SCEN if res["pooled"][sid]["time"]["mean"] < 290]
    res["floor_group"] = floor
    res["anova"] = {}
    for k in ["time", "cost", "critical", "disruption", "waste"]:
        g_all = [[x[k] for x in pooled[sid]] for sid, _ in SCEN]
        g_floor = [[x[k] for x in pooled[sid]] for sid in floor]
        f1, p1 = stats.f_oneway(*g_all)
        f2, p2 = stats.f_oneway(*g_floor)
        h2, ph2 = stats.kruskal(*g_floor)
        res["anova"][k] = {"F_all": float(f1), "p_all": float(p1), "F_floor": float(f2),
                           "p_floor": float(p2), "KW_floor": float(h2), "p_KW_floor": float(ph2)}

    # 6) Ayırt edici üç eksenle (süre, maliyet, kritik kapsama) sıralama kararlılığı
    KEYS3 = ["time", "cost", "critical"]
    res["ranks3"] = []
    for e in exps:
        rows = []
        for sid, _ in SCEN:
            r = {"senaryo": sid}
            for k in KEYS3:
                r[k] = float(np.mean([x[k] for x in e[sid]]))
            rows.append(r)
        rows = normalize_skorlar(rows, KEYS3)
        for r in rows:
            r["ms"] = float(np.mean([r["scores"][k] for k in KEYS3]))
        order = sorted(rows, key=lambda r: -r["ms"])
        res["ranks3"].append({r["senaryo"]: {"rank": i + 1, "ms": r["ms"]} for i, r in enumerate(order)})

    # 7) Birleştirilmiş ortalamalarla 5 ve 3 eksenli skorlar + ağırlık duyarlılığı
    def pooled_scores(keys):
        rows = [{"senaryo": sid, **{k: res["pooled"][sid][k]["mean"] for k in keys}} for sid, _ in SCEN]
        rows = normalize_skorlar(rows, keys)
        for r in rows:
            r["ms"] = float(np.mean([r["scores"][k] for k in keys]))
        order = sorted(rows, key=lambda r: -r["ms"])
        for i, r in enumerate(order):
            r["rank"] = i + 1
        return rows
    p5, p3 = pooled_scores(KEYS), pooled_scores(KEYS3)
    res["pooled_scores5"] = {r["senaryo"]: {"ms": r["ms"], "rank": r["rank"], "scores": r["scores"]} for r in p5}
    res["pooled_scores3"] = {r["senaryo"]: {"ms": r["ms"], "rank": r["rank"], "scores": r["scores"]} for r in p3}
    S5 = np.array([[r["scores"][k] for k in KEYS] for r in p5])
    tot5 = W @ S5.T
    ids5 = [r["senaryo"] for r in p5]
    res["weights_pooled"] = {
        "first": {sid: int((tot5.argmax(axis=1) == i).sum()) for i, sid in enumerate(ids5)},
        "last": {sid: int((tot5.argmin(axis=1) == i).sum()) for i, sid in enumerate(ids5)},
    }

    json.dump(res, open("sonuclar_saglamlik.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("yazıldı: sonuclar_saglamlik.json")


if __name__ == "__main__":
    main()
