"""Bölüm 4.8 şekilleri: Şekil 4.7 (sıra kararlılığı) ve Şekil 4.8 (üretim önceliği)."""
import json, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"font.family": "Liberation Serif", "font.size": 12,
                     "axes.edgecolor": "#222222", "savefig.facecolor": "white"})
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
NAMES = {"S1": "Referans Dağılım", "S2": "Eşit Dağılım", "S3": "Gıda Ağırlıklı",
         "S4": "Hijyen Ağırlıklı (Salgın)", "S5": "Bebek/Bakım Ağırlıklı", "S6": "Su+Battaniye Ağırlıklı",
         "S7": "Sadece Temel Gıda", "S8": "Sadece Hijyen", "S9": "Sadece Bebek/Bakım",
         "S10": "Sadece Su+Battaniye", "S11": "Gıda+Hijyen İkilisi", "S12": "Bebek+Su/Battaniye İkilisi",
         "S13": "Akut İlk Müdahale", "S14": "Uzamış Kriz", "S15": "Kış Koşulları"}
BLUE, ORANGE, GRID = "#1F4E9C", "#D9622B", "#BBBBBB"

r = json.load(open("sonuclar_saglamlik.json", encoding="utf-8"))
ids = [f"S{i}" for i in range(1, 16)]
rk5 = {s: [rep[s]["rank"] for rep in r["repeats"]] for s in ids}
rk3 = {s: [rep[s]["rank"] for rep in r["ranks3"]] for s in ids}
order = sorted(ids, key=lambda s: (np.median(rk5[s]), np.mean(rk5[s])))
fig, ax = plt.subplots(figsize=(8.2, 6.6), dpi=200)
for i, s in enumerate(order):
    y = len(order) - 1 - i
    lo, hi = min(rk5[s]), max(rk5[s])
    q1, q3 = np.percentile(rk5[s], [25, 75])
    ax.plot([lo, hi], [y + 0.12, y + 0.12], color=BLUE, lw=1.4, alpha=0.55, solid_capstyle="round")
    ax.plot([q1, q3], [y + 0.12, y + 0.12], color=BLUE, lw=5, solid_capstyle="round")
    ax.plot(np.median(rk5[s]), y + 0.12, "o", ms=8, color="white", mec=BLUE, mew=2)
    lo3, hi3 = min(rk3[s]), max(rk3[s])
    ax.plot([lo3, hi3], [y - 0.18, y - 0.18], color=ORANGE, lw=2.2, solid_capstyle="round")
    ax.plot(np.median(rk3[s]), y - 0.18, "D", ms=7, color=ORANGE, mec="white", mew=1.2)
ax.set_yticks(range(len(order)))
ax.set_yticklabels([f"{s} – {NAMES[s]}" for s in reversed(order)])
ax.set_xticks(range(1, 16)); ax.set_xlim(0.5, 15.5); ax.invert_xaxis()
ax.set_xlabel("Genel sıralamadaki yer (1 = en iyi)")
ax.grid(axis="x", color=GRID, lw=0.6, alpha=0.6); ax.set_axisbelow(True)
for sp in ["top", "right"]:
    ax.spines[sp].set_visible(False)
from matplotlib.lines import Line2D
leg = [Line2D([0], [0], color=BLUE, lw=5, marker="o", mfc="white", mec=BLUE, ms=8,
              label="Beş kriter: medyan, çeyrekler arası (kalın) ve en küçük–en büyük (ince)"),
       Line2D([0], [0], color=ORANGE, lw=2.2, marker="D", mfc=ORANGE, mec="white", ms=7,
              label="Üç ayırt edici kriter (süre, maliyet, kritik kapsama): medyan ve aralık")]
ax.legend(handles=leg, loc="upper center", bbox_to_anchor=(0.42, -0.11), frameon=False, fontsize=11)
ax.set_title("Yirmi bağımsız deney tekrarında senaryoların sıralamadaki yeri", fontsize=13)
fig.tight_layout()
fig.savefig(f"{OUT}/sekil_4_7_sira_kararliligi.png")

# Şekil 4.8 — üretim önceliği
o = json.load(open("sonuclar_oncelik.json", encoding="utf-8"))
sel = [s for s in ids if abs(o[s]["mevcut_GHBD"]["critical"] - o[s]["bebek_oncelikli_BGHD"]["critical"]) > 1]
sel = sorted(sel, key=lambda s: o[s]["mevcut_GHBD"]["critical"])
fig, ax = plt.subplots(figsize=(8.2, 5.4), dpi=200)
h = 0.38
for i, s in enumerate(sel):
    y = len(sel) - 1 - i
    a = o[s]["mevcut_GHBD"]["critical"]; b = o[s]["bebek_oncelikli_BGHD"]["critical"]
    ax.barh(y + h / 2 + 0.02, a, height=h, color="#7F9FCC", edgecolor="white", lw=1)
    ax.barh(y - h / 2 - 0.02, b, height=h, color=BLUE, edgecolor="white", lw=1)
    ax.text(a + 3, y + h / 2 + 0.02, f"{a:.0f}", va="center", fontsize=11)
    ax.text(b + 3, y - h / 2 - 0.02, f"{b:.0f}", va="center", fontsize=11)
ax.set_yticks(range(len(sel)))
ax.set_yticklabels([f"{s} – {NAMES[s]}" for s in reversed(sel)])
ax.set_xlabel("Kritik kapsama: bebek/bakım talebinin tamamlandığı an (saat)")
ax.set_xlim(0, 300)
ax.axvline(280.8, color="#555555", lw=1, ls="--")
ax.text(282, len(sel) - 0.45, "taban süre\n(≈281 sa)", fontsize=10, color="#333333", va="top")
for sp in ["top", "right"]:
    ax.spines[sp].set_visible(False)
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color="#7F9FCC", label="Mevcut üretim sırası (Gıda → Hijyen → Bebek → Diğer)"),
                   Patch(color=BLUE, label="Bebek/bakım öncelikli sıra (Bebek → Gıda → Hijyen → Diğer)")],
          loc="upper center", bbox_to_anchor=(0.4, -0.13), frameon=False, fontsize=11)
ax.set_title("Üretim öncelik sırasının kritik kapsamaya etkisi", fontsize=13)
fig.tight_layout()
fig.savefig(f"{OUT}/sekil_4_8_uretim_onceligi.png")
print("ok", sel)
