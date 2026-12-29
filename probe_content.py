# -*- coding: utf-8 -*-
"""probe_content.py —— 内容体检：分类能不能出来、点进去有没有片
采集站：?ac=class → 取首个分类 → ?ac=videolist&t=id&pg=1
远程规则站：GET ext 里的规则地址，看 200 且能解析 JSON
输出 dist/content_probe.json
"""
import json, os, glob, re, urllib.request, urllib.parse, concurrent.futures as cf
from collections import Counter

ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/100 Mobile Safari/537.36"}

def safe(u):
    try: return urllib.parse.quote(u, safe=":/?#[]@!$&'()*+,;=%")
    except Exception: return u

def get(u, timeout=9):
    return urllib.request.urlopen(urllib.request.Request(safe(u), headers=UA), timeout=timeout).read()

def sites():
    seen, out = set(), []
    for pat in ("class_lib2", "js_all2", "py_all2", "collect2"):
        for f in glob.glob(os.path.join(DIST, pat, "*.json")):
            try: d = json.load(open(f, encoding="utf-8"))
            except Exception: continue
            for s in d.get("sites", []):
                k = (s.get("key"), s.get("api"))
                if k in seen: continue
                seen.add(k); out.append(s)
    return out

def probe_collect(s):
    api = s["api"].strip()
    if "xml" in api.lower():
        sep = "&" if "?" in api else "?"
        try:
            t = get(api + sep + "ac=class").decode("utf-8", "ignore")
            n_ty = t.count("<ty ")
            if not n_ty: return "empty-class", 0, 0
            m = re.search(r'<ty id="([^"]+)"', t)
            tid = m.group(1) if m else ""
            t2 = get(api + sep + "ac=videolist&t=%s&pg=1" % tid).decode("utf-8", "ignore")
            n_v = t2.count("<video>")
            return ("ok" if n_v else "empty-list"), n_ty, n_v
        except Exception:
            return "dead", 0, 0
    sep = "&" if "?" in api else "?"
    try:
        raw = get(api + sep + "ac=class")
        txt = raw.decode("utf-8", "ignore")
        j = json.loads(txt[txt.find("{"):]) if "{" in txt else {}
        cls = j.get("class") or []
        if not cls: return "empty-class", 0, 0
        tid = cls[0].get("type_id", "")
        raw2 = get(api + sep + "ac=videolist&t=%s&pg=1" % urllib.parse.quote(str(tid)))
        t2 = raw2.decode("utf-8", "ignore")
        j2 = json.loads(t2[t2.find("{"):]) if "{" in t2 else {}
        lst = j2.get("list") or []
        return ("ok" if lst else "empty-list"), len(cls), len(lst)
    except Exception as e:
        return "dead", 0, 0

def probe_exturl(s):
    e = s.get("ext") or ""
    if not isinstance(e, str): return "skip", 0
    u = None
    if e.startswith("$$$"):
        p = e.split("$$$"); u = p[1] if len(p) > 1 else None
    elif e.startswith("http"):
        u = e.split("$$$")[0]
    if not u or not u.startswith("http"): return "skip", 0
    try:
        b = get(u)
        t = b.decode("utf-8", "ignore")
        if "{" in t and "}" in t:
            json.loads(t[t.find("{"):t.rfind("}") + 1]); return "ok", len(b)
        return "not-json", len(b)
    except Exception as e:
        return "dead:" + type(e).__name__, 0

def is_collect(api):
    a = api.lower().split("?")[0]
    if a.endswith((".js", ".py", ".txt", ".json", ".m3u8", ".html")): return False
    if "drpy" in a: return False
    return api.startswith("http") and ("provide/vod" in api or "ac=" in api or "api.php" in api)

def main():
    ss = sites()
    cols = [s for s in ss if is_collect(s.get("api", ""))]
    extu = [s for s in ss if str(s.get("api", "")).startswith("csp_") and str(s.get("ext") or "").startswith(("http", "$$$"))]
    print("采集站", len(cols), "| csp 远程规则站", len(extu))
    res = []
    with cf.ThreadPoolExecutor(max_workers=40) as ex:
        futs = {ex.submit(probe_collect, s): ("http", s) for s in cols}
        futs.update({ex.submit(probe_exturl, s): ("csp", s) for s in extu})
        for fu in cf.as_completed(futs, timeout=600):
            kind, s = futs[fu]
            try: st, a, b = fu.result()
            except Exception as e: st, a, b = "err:" + type(e).__name__, 0, 0
            res.append({"kind": kind, "key": s.get("key"), "name": s.get("name"),
                        "api": s.get("api", "")[:120], "status": st, "cls": a, "items": b})
    c1 = Counter(r["status"] for r in res if r["kind"] == "http")
    c2 = Counter(r["status"] for r in res if r["kind"] == "csp")
    print("\n采集站:", dict(c1))
    print("远程规则:", dict(c2))
    json.dump({"total": len(res), "collect": dict(c1), "csp": dict(c2), "rows": res},
              open(os.path.join(DIST, "content_probe.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for st in ("empty-class", "empty-list", "dead"):
        n = [r for r in res if r["kind"] == "http" and r["status"] == st]
        if n: print(f"\n采集站 {st} 例:", [(r["name"], r["api"][:60]) for r in n[:5]])

if __name__ == "__main__":
    main()
