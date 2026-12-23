"""Cost and token analysis of the Opus 5.6 runs: per token type, per task and per problem type.

Reads the Claude Code transcripts of tools/blind/plus/results/{2d,3d} (the last `result` event of each task
holds the cumulative modelUsage and cost) and the graded summaries, and writes gen_cost.tex (macros and the
table) and fig_cost.pdf. The cost of each token type uses the list prices that reproduce the recorded cost
exactly (checked below by least squares across all tasks).
"""
import csv, glob, json, os
import numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "..", "tools", "blind", "plus", "results")
KEYS = ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens", "outputTokens")
NAMES = ("Fresh input", "Cache write", "Cache read", "Output")
CAT = {"dam": "Dam", "embankment": "Embankment", "excavation": "Excavation", "foundation": "Foundation",
       "ground-improvement": "Ground improvement", "pile": "Pile", "reinforced-soil": "Reinforced soil",
       "slope": "Slope", "tunnel": "Tunnel"}


def load(run):
    summ = {r["task_id"]: r for r in csv.DictReader(open(os.path.join(RES, f"summary_{run}.csv")))}
    out = {}
    for f in sorted(glob.glob(os.path.join(RES, run, "*", "transcript.jsonl"))):
        task = f.split(os.sep)[-2]
        last = None
        for line in open(f):
            if '"type":"result"' in line.replace(" ", ""):
                try: last = json.loads(line)
                except ValueError: pass
        if not last or task not in summ or summ[task]["ran"] != "True": continue
        mu = last.get("modelUsage", {})
        tok = np.array([sum(m.get(k, 0) for m in mu.values()) for k in KEYS], float)
        think = sum(m.get("thinkingTokens", 0) for m in mu.values())
        r = summ[task]
        out[task] = dict(tok=tok, think=think, cost=sum(m.get("costUSD", 0) for m in mu.values()), cat=r["category"],
                         score=float(r["numeric"] or 0), wall=float(r["wall_min"] or 0), fe=float(r["fe_calls"] or 0))
    return out


R2, R3 = load("2d"), load("3d")
allr = list(R2.values()) + list(R3.values())
X = np.array([r["tok"] for r in allr]); y = np.array([r["cost"] for r in allr])
price, *_ = np.linalg.lstsq(X, y, rcond=None)          # USD per token, recovered from the records
assert np.abs(X @ price - y).max() < 1e-6, "recorded cost is not linear in the token counts"
price_m = price * 1e6

def comp_cost(r): return r["tok"] * price

T2 = np.array([r["tok"] for r in R2.values()]); C2 = np.array([r["cost"] for r in R2.values()])
compC = np.array([comp_cost(r) for r in R2.values()]).sum(0)
share_cost = compC / compC.sum() * 100
share_tok = T2.sum(0) / T2.sum() * 100
proc = T2.sum(1)                                       # tokens the model read or wrote per task
think = np.array([r["think"] for r in R2.values()])
score2 = np.array([r["score"] for r in R2.values()])
rho = np.corrcoef(np.argsort(np.argsort(C2)), np.argsort(np.argsort(score2)))[0, 1]

# per problem type (2D, complete run)
cats = sorted({r["cat"] for r in R2.values()}, key=lambda c: -float(np.mean([r["cost"] for r in R2.values() if r["cat"] == c])))
rows = []
for c in cats:
    rs = [r for r in R2.values() if r["cat"] == c]
    rows.append(dict(cat=c, n=len(rs), cost=np.mean([r["cost"] for r in rs]),
                     proc=np.median([r["tok"].sum() for r in rs]) / 1e6, out=np.median([r["tok"][3] for r in rs]) / 1e3,
                     wall=np.median([r["wall"] for r in rs]), fe=np.median([r["fe"] for r in rs]),
                     score=np.mean([r["score"] for r in rs]), comp=np.mean([comp_cost(r) for r in rs], 0)))

# 3D against 2D on the tasks both finished
both = [t for t in R3 if t in R2]
c3, c2b = sum(R3[t]["cost"] for t in both), sum(R2[t]["cost"] for t in both)
p3, p2b = sum(R3[t]["tok"].sum() for t in both), sum(R2[t]["tok"].sum() for t in both)

M = {"costTotal": f"{C2.sum():.0f}", "costMed": f"{np.median(C2):.2f}", "costMean": f"{C2.mean():.2f}",
     "costMin": f"{C2.min():.2f}", "costMax": f"{C2.max():.2f}",
     "tokTotal": f"{T2.sum() / 1e6:.0f}", "procMed": f"{np.median(proc) / 1e6:.1f}",
     "outMed": f"{np.median(T2[:, 3]) / 1e3:.0f}", "outTotal": f"{T2[:, 3].sum() / 1e6:.1f}",
     "thinkShare": f"{think.sum() / T2[:, 3].sum() * 100:.0f}",
     "shareTokRead": f"{share_tok[2]:.1f}", "shareCostRead": f"{share_cost[2]:.0f}", "shareCostWrite": f"{share_cost[1]:.0f}",
     "shareCostOut": f"{share_cost[3]:.0f}", "shareCostIn": f"{share_cost[0]:.1f}",
     "priceIn": f"{price_m[0]:.2f}", "priceWrite": f"{price_m[1]:.2f}", "priceRead": f"{price_m[2]:.2f}", "priceOut": f"{price_m[3]:.2f}",
     "costScoreRho": f"{rho:.2f}", "costPerPoint": f"{C2.sum() / score2.sum():.2f}",
     "costCatHi": CAT[rows[0]["cat"]], "costCatHiVal": f"{rows[0]['cost']:.2f}",
     "costCatLo": CAT[rows[-1]["cat"]], "costCatLoVal": f"{rows[-1]['cost']:.2f}",
     "costBothN": str(len(both)), "costThreeRatio": f"{c3 / c2b:.2f}", "tokThreeRatio": f"{p3 / p2b:.2f}",
     "costThreePer": f"{c3 / len(both):.2f}", "costTwoPerBoth": f"{c2b / len(both):.2f}",
     "readThree": f"{np.mean([R3[t]['tok'][2] for t in both]) / 1e6:.1f}", "readTwo": f"{np.mean([R2[t]['tok'][2] for t in both]) / 1e6:.1f}",
     "outRatioThree": f"{(sum(R3[t]['tok'][3] for t in both) / sum(R2[t]['tok'][3] for t in both) - 1) * 100:.0f}",
     "wallThreeBoth": f"{np.median([R3[t]['wall'] for t in both]):.0f}", "wallTwoBoth": f"{np.median([R2[t]['wall'] for t in both]):.0f}",
     "procCatHi": f"{rows[0]['proc']:.1f}"}
with open(os.path.join(HERE, "gen_cost.tex"), "w") as f:
    for k, v in M.items(): f.write(f"\\newcommand{{\\{k}}}{{{v}}}\n")
    f.write("\\newcommand{\\costTable}{%\n\\begin{tabular}{@{}lrrrrrrr@{}}\n\\toprule\n"
            "Problem type & Tasks & Cost per task & Tokens per task & Output per task & Wall time & Tellus calls & Score \\\\\n"
            " & & (USD, mean) & (M, median) & (k, median) & (min, median) & (median) & (mean) \\\\\n\\midrule\n")
    for r in rows:
        f.write(f"{CAT[r['cat']]} & {r['n']} & {r['cost']:.2f} & {r['proc']:.1f} & {r['out']:.0f} & {r['wall']:.0f} & {r['fe']:.0f} & {r['score']:.2f} \\\\\n")
    f.write(f"\\midrule\nAll & {len(R2)} & {C2.mean():.2f} & {np.median(proc) / 1e6:.1f} & {np.median(T2[:, 3]) / 1e3:.0f} & "
            f"{np.median([r['wall'] for r in R2.values()]):.0f} & {np.median([r['fe'] for r in R2.values()]):.0f} & {score2.mean():.2f} \\\\\n"
            "\\bottomrule\n\\end{tabular}}\n")

# figure: mean cost per task by problem type, split by token type, beside the mean score
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
TXT, SEC, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
plt.rcParams.update({"font.size": 8.5, "axes.edgecolor": SEC, "axes.labelcolor": TXT, "xtick.color": SEC, "ytick.color": SEC,
                     "font.family": "DejaVu Sans", "pdf.fonttype": 42})
fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.4, 3.0), sharey=True, gridspec_kw={"width_ratios": [2.3, 1]})
yy = np.arange(len(rows))[::-1]
order = (2, 1, 3); cols = {2: BLUE, 1: AQUA, 3: ORANGE}   # fresh input is under 0.1 % of the cost and is left out
left = np.zeros(len(rows))
for k in order:
    v = np.array([r["comp"][k] for r in rows])
    a1.barh(yy, v, left=left, height=0.62, color=cols[k], edgecolor="white", lw=1.0, label=NAMES[k])
    left += v
for yi, r in zip(yy, rows): a1.text(r["cost"] + 0.05, yi, f"{r['cost']:.2f}", va="center", fontsize=7.5, color=TXT)
a1.set_yticks(yy); a1.set_yticklabels([f"{CAT[r['cat']]} ({r['n']})" for r in rows])
a1.set_xlabel("Mean cost per task (USD), Opus 5.6 + Tellus 2D"); a1.set_xlim(0, max(r["cost"] for r in rows) * 1.18)
a1.legend(frameon=False, fontsize=7.5, loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=3, handlelength=1.2)
a2.barh(yy, [r["score"] for r in rows], height=0.62, color="#8a8a8a")
for yi, r in zip(yy, rows): a2.text(r["score"] + 0.02, yi, f"{r['score']:.2f}", va="center", fontsize=7.5, color=TXT)
a2.set_xlim(0, 1); a2.set_xlabel("Mean score")
for ax in (a1, a2):
    ax.spines[["top", "right"]].set_visible(False); ax.grid(axis="x", color=GRID, lw=0.7); ax.set_axisbelow(True)
fig.tight_layout(); fig.savefig(os.path.join(HERE, "fig_cost.pdf"))
print("cost:", {k: M[k] for k in ("costTotal", "costMed", "tokTotal", "shareCostRead", "shareCostWrite", "shareCostOut", "costScoreRho", "costThreeRatio", "costBothN")})
print("prices $/Mtok:", price_m.round(3))
for r in rows: print(f"{r['cat']:20s} n={r['n']:2d} cost={r['cost']:.2f} proc={r['proc']:.1f}M out={r['out']:.0f}k score={r['score']:.2f}")
