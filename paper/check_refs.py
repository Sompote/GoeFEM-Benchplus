"""Check every reference of the paper against Crossref and find its DOI.

Collects the main reference list of paper.tex and the generated source list gen_bib.tex, queries Crossref with
each full reference string, and accepts the top hit only if its title, first author and year agree with the
reference. It then compares volume and first page. Results go to refs_doi.json (cached: delete an entry to
re-query it), and a report is printed with every mismatch to fix by hand. arXiv preprints get their DataCite DOI
10.48550/arXiv.<id>. Entries without a DOI (books, software, web pages, manuscripts) are reported as such.
Overrides in refs_manual.json (a list of {"match": start of the reference, "doi", "status", "note"}) win over the lookup.
"""
import json, os, re, time, unicodedata, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "refs_doi.json")
MANUAL = os.path.join(HERE, "refs_manual.json")
UA = "GeoFEM-Bench-refcheck/1.0"


def detex(s):
    s = re.sub(r"\\url\{[^}]*\}", "", s)
    s = re.sub(r"\\['`\"^~=.]\{?([A-Za-z])\}?", r"\1", s)
    s = re.sub(r"\\c\{([a-z])\}", r"\1", s)
    s = re.sub(r"\\[a-zA-Z]+\s*", " ", s).replace("{", "").replace("}", "").replace("--", "-").replace("\\&", "&")
    return re.sub(r"\s+", " ", s).strip()


def norm(s):
    s = re.sub(r"[^\w]+", " ", unicodedata.normalize("NFKD", s)).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", s)


def refs():
    out = {}
    text = open(os.path.join(HERE, "paper.tex")).read() + "\n" + open(os.path.join(HERE, "gen_bib.tex")).read()
    for m in re.finditer(r"\\bibitem\{([^}]+)\}\s*(.*?)(?=\n\\bibitem|\n\\input|\n\\end\{thebibliography\}|\Z)", text, re.S):
        out[m.group(1)] = detex(m.group(2).strip())
    return out


def crossref(q):
    url = "https://api.crossref.org/works?rows=3&query.bibliographic=" + urllib.parse.quote(q[:400])
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            return json.load(urllib.request.urlopen(req, timeout=40))["message"]["items"]
        except Exception:
            time.sleep(2 + 3 * attempt)
    return None


def judge(ref, it):
    words = norm(ref)
    title = norm((it.get("title") or [""])[0])
    tw = [w for w in title if len(w) > 2]
    overlap = sum(w in words for w in tw) / max(len(tw), 1)
    fam = norm((it.get("author") or [{}])[0].get("family", "")) if it.get("author") else []
    auth = bool(fam) and fam[0] in words[:12]
    yr = None
    for k in ("published-print", "published-online", "issued"):
        dp = (it.get(k) or {}).get("date-parts") or [[None]]
        if dp[0][0]: yr = dp[0][0]; break
    years = [int(y) for y in re.findall(r"\b((?:19|20)\d{2})[a-z]?\b", ref)]
    year_ok = yr in years or any(abs(yr - y) <= 1 for y in years) if yr else False
    return overlap, auth, yr, years, year_ok


def check(item):
    key, ref = item
    d = re.search(r"doi:\s*(10\.\S+?)[.;,]?(?:\s|$)", ref)
    if d:
        return key, {"ref": ref, "doi": d.group(1).lower(), "status": "ok", "via": "in reference"}
    m = re.search(r"arXiv[:\s]*(\d{4}\.\d{4,5})", ref)
    if m:
        return key, {"ref": ref, "doi": f"10.48550/arXiv.{m.group(1)}", "status": "ok", "via": "arxiv"}
    items = crossref(ref)
    if items is None:
        return key, {"ref": ref, "doi": None, "status": "lookup-failed"}
    best = None
    for it in items:
        ov, auth, yr, years, yok = judge(ref, it)
        cand = {"ref": ref, "doi": it["DOI"].lower(), "cr_title": (it.get("title") or [""])[0],
                "cr_journal": (it.get("container-title") or [""])[0], "cr_year": yr, "cr_volume": it.get("volume"),
                "cr_page": it.get("page"), "cr_author": (it.get("author") or [{}])[0].get("family"),
                "title_overlap": round(ov, 2), "author_ok": auth, "year_ok": yok, "via": "crossref"}
        if (ov >= 0.8 and auth) or (ov >= 0.95 and yok and not it.get("author")):
            issues = []
            if yr and not yok: issues.append(f"year: ref {years} vs Crossref {yr}")
            if not any(str(yr) == str(y) for y in years) and yok: issues.append(f"year off by one: ref {years} vs Crossref {yr}")
            vol = str(it.get("volume") or "")
            if vol and not re.search(rf"\b{re.escape(vol)}\b", ref): issues.append(f"volume: Crossref {vol}")
            pg = str(it.get("page") or "").split("-")[0]
            if pg and re.search(r"\b\d+\s*-\s*\d+\b", ref) and not re.search(rf"\b{re.escape(pg)}\b", ref):
                issues.append(f"first page: Crossref {it.get('page')}")
            cand["issues"] = issues
            cand["status"] = "ok" if not issues else "check"
            return key, cand
        if best is None or ov > best["title_overlap"]:
            best = cand
    best = best or {"ref": ref}
    best["status"] = "no-match"; best["doi"] = None
    return key, best


def main():
    R = refs()
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    manual = json.load(open(MANUAL)) if os.path.exists(MANUAL) else []
    todo = [(k, v) for k, v in R.items() if k not in cache or cache[k].get("ref") != v or cache[k]["status"] in ("lookup-failed", "no-match", "check")]
    with ThreadPoolExecutor(6) as ex:
        for k, res in ex.map(check, todo):
            cache[k] = res
    cache = {k: cache[k] for k in R}
    for v in manual:                       # overrides, matched on the start of the reference text
        for k in cache:
            if cache[k]["ref"].startswith(v["match"]):
                cache[k].update({"doi": v.get("doi"), "status": v.get("status", "manual"), "note": v.get("note")})
    json.dump(cache, open(CACHE, "w"), indent=1, ensure_ascii=False)
    # citation keys: cited but undefined, defined but never cited
    tex = "".join(open(os.path.join(HERE, f)).read() for f in ("paper.tex", "gen_appendix.tex", "gen_sources.tex"))
    cited = {k.strip() for g in re.findall(r"\\cite\{([^}]*)\}", tex) for k in g.split(",")}
    print(f"{len(R)} references; cited but undefined: {sorted(cited - set(R)) or 'none'}; never cited: {sorted(set(R) - cited) or 'none'}")
    from collections import Counter
    print(Counter(v["status"] for v in cache.values()))
    for k, v in cache.items():
        if v["status"] not in ("ok",):
            print(f"\n[{v['status']}] {k}: {v['ref'][:160]}")
            if v.get("cr_title"): print(f"   Crossref: {v.get('cr_author')} {v.get('cr_year')} '{v['cr_title'][:110]}' {v.get('cr_journal')} {v.get('cr_volume')} {v.get('cr_page')} doi {v.get('doi')}")
            for i in v.get("issues", []): print("   -", i)
            if v.get("note"): print("   note:", v["note"])


if __name__ == "__main__":
    main()
