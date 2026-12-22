"""Write gen_stats.tex (LaTeX macros) from stats.json, so the paper's numbers come from the data."""
import json
S = json.load(open("stats.json")); R = S["runs"]; F = S["feClass"]; P = S["paired2d"]; T = S["p23"]
f2 = lambda x: f"{x:.2f}"; pc = lambda x: f"{100*x:.0f}"
m = {
 "nCases": S["nCases"], "nReleased": S["nReleased"], "nPending": S["nPending"], "nQuant": S["nQuant"], "nDigit": S["nDigit"],
 "pDigit": pc(S["nDigit"] / S["nQuant"]), "nSources": S["nSources"], "nHard": S["diff"]["hard"], "nMedium": S["diff"]["medium"],
 "nConfHigh": S["conf"]["high"], "nConfMed": S["conf"]["medium"], "nLeakHigh": S["leak"].get("high", 0) + S["leak"].get("medium-high", 0),
 "feCalN": F["Calibrated"]["n"], "feCal": f2(F["Calibrated"]["score"]), "feCalErr": pc(F["Calibrated"]["medErr"]),
 "feBCN": F["Class B/C"]["n"], "feBC": f2(F["Class B/C"]["score"]), "feBCErr": pc(F["Class B/C"]["medErr"]),
 "feAN": F["Class A"]["n"], "feA": f2(F["Class A"]["score"]), "feAErr": pc(F["Class A"]["medErr"]),
 "feUN": F["untagged"]["n"], "feU": f2(F["untagged"]["score"]),
 "tdN": R["2d"]["n"], "tdMean": f2(R["2d"]["mean"]), "tdLo": f2(R["2d"]["ci"][0]), "tdHi": f2(R["2d"]["ci"][1]),
 "tdNq": R["2d"]["nq"], "tdMedErr": pc(R["2d"]["medErr"]), "tdWten": pc(R["2d"]["w10"]), "tdWtwenty": pc(R["2d"]["w20"]),
 "tdWthirty": pc(R["2d"]["w30"]), "tdWfifty": pc(R["2d"]["w50"]), "tdUnder": pc(R["2d"]["under"]), "tdOver": pc(R["2d"]["over"]),
 "tdMedSigned": pc(-R["2d"]["medSigned"]), "tdCost": f"{R['2d']['cost']:.0f}", "tdCostPer": f2(R["2d"]["costPer"]),
 "tdWall": f"{R['2d']['wallMed']:.0f}", "tdTO": R["2d"]["nTO"],
 "ttN": R["3d"]["n"], "ttMean": f2(R["3d"]["mean"]), "ttNq": R["3d"]["nq"], "ttMedErr": pc(R["3d"]["medErr"]),
 "ttUnder": pc(R["3d"]["under"]), "ttCostPer": f2(R["3d"]["costPer"]), "ttWall": f"{R['3d']['wallMed']:.0f}",
 "pAN": P["Class A"]["n"], "pAagent": f2(P["Class A"]["agent"]), "pAfe": f2(P["Class A"]["fe"]), "pAcases": len(P["Class A"]["cases"]),
 "pBCN": P["Class B/C"]["n"], "pBCagent": f2(P["Class B/C"]["agent"]), "pBCfe": f2(P["Class B/C"]["fe"]), "pBCcases": len(P["Class B/C"]["cases"]),
 "pCalN": P["Calibrated"]["n"], "pCalagent": f2(P["Calibrated"]["agent"]), "pCalfe": f2(P["Calibrated"]["fe"]),
 "pttN": T["n"], "pttTwo": f2(T["d2"]), "pttThree": f2(T["d3"]),
}
# paired 2D/3D win counts, and the 2D score under symmetric log-ratio bands (a robustness check)
import math, statistics as st, collections
m["pttWinThree"] = sum(y > x for _, x, y in T["cases"]); m["pttWinTwo"] = sum(x > y for _, x, y in T["cases"])
PQ = json.load(open("perq.json"))
def band(e, tol, lims):
    for lim, sc in zip(lims, (1, .75, .5)):
        if e <= lim: return sc
    return .25 if e <= max(tol, lims[3]) else 0
per = collections.defaultdict(list)
for q in PQ["2d"]:
    c = json.load(open(f"../cases/{q['case']}.json"))["quantities"][q["q"]]
    v, mm = q["agent"], q["meas"]
    s2 = 0 if v * mm <= 0 else band(abs(math.log(v / mm)), math.log(1 + c["tol"]), tuple(math.log(x) for x in (1.1, 1.2, 1.3, 1.4)))
    per[q["case"]].append((s2, c.get("weight", 1)))
m["tdLogMean"] = f2(st.mean(sum(a * w for a, w in v) / sum(w for _, w in v) for v in per.values()))
for k, v in R["2d"]["bycat"].items():
    m["cat" + "".join(w.capitalize() for w in k.split("-"))] = f2(v)
open("gen_stats.tex", "w").write("".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in m.items()))
print(len(m), "macros")
