#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""py_split_all.py —— 把全库 py 站全量收录成仓，一个不丢
  · 地址在本仓（nzsm/mir）下的：直接可用
  · 外部地址：并发实测，200 且含 class Spider 的算可用；其余单列「未验证」仓
  输出 dist/py_all/*.json + dist/py_all_index.json
"""
import collections, concurrent.futures as cf, glob, hashlib, json, os, re, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"
PROXY = re.compile(r"^https?://(gh-proxy\.org|gh-proxy\.com|ghfast\.top|ghproxy\.net|ghproxy\.link)/", re.I)
MAX_PER = 1200
UA = {"User-Agent": "Mozilla/5.0"}


def is_py(s):
    a = str(s or "").split("?")[0].lower()
    return a.endswith(".py")


def probe(url):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=9) as r:
            body = r.read(400000).decode("utf-8", "ignore")
            return r.status == 200 and ("class Spider" in body or "def homeContent" in body)
    except Exception:
        return False


def main():
    sites, seen = [], set()
    for f in glob.glob(os.path.join(ROOT, "lib", "*", "*.json")):
        repo = os.path.basename(os.path.dirname(f))
        try:
            cfg = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for st in cfg.get("sites") or []:
            if not isinstance(st, dict) or not st.get("key"):
                continue
            api = PROXY.sub("", str(st.get("api") or ""), count=1).strip()
            ext = PROXY.sub("", str(st.get("ext") or ""), count=1).strip()
            if not is_py(api):
                continue
            sig = (st["key"], st.get("name"), api)
            if sig in seen:
                continue
            seen.add(sig)
            it = dict(st); it["api"] = api; it["_repo"] = repo
            sites.append(it)
    print("全库 py 站", len(sites))

    local = [s for s in sites if s["api"].startswith(BASE)]
    ext = [s for s in sites if not s["api"].startswith(BASE)]
    print("  本仓", len(local), "| 外部", len(ext))
    uniq = sorted({s["api"] for s in ext})
    ok = set()
    with cf.ThreadPoolExecutor(max_workers=48) as ex:
        for u, r in zip(uniq, ex.map(probe, uniq)):
            if r:
                ok.add(u)
    print("  外部实测可用脚本", len(ok), "/", len(uniq))

    groups = {"local": [s for s in local],
              "ext_ok": [s for s in ext if s["api"] in ok],
              "ext_bad": [s for s in ext if s["api"] not in ok]}

    os.makedirs(os.path.join(OUT, "py_all"), exist_ok=True)
    rows = []
    for tag, arr in groups.items():
        if not arr:
            continue
        by = collections.defaultdict(list)
        for s in arr:
            by[s["_repo"]].append(s)
        for repo, lst in by.items():
            parts = (len(lst) + MAX_PER - 1) // MAX_PER
            for i in range(parts):
                ch = [dict(x) for x in lst[i * MAX_PER:(i + 1) * MAX_PER]]
                for x in ch:
                    x.pop("_repo", None)
                slug = re.sub(r"[^a-zA-Z0-9]+", "_", repo)[:18].strip("_") + "_" + hashlib.md5((tag + repo).encode()).hexdigest()[:6]
                fn = slug if parts == 1 else "%s_%d" % (slug, i + 1)
                json.dump({"sites": ch}, open(os.path.join(OUT, "py_all", fn + ".json"), "w", encoding="utf-8"),
                          ensure_ascii=False, separators=(",", ":"))
                pre = {"local": "py·", "ext_ok": "py外源·", "ext_bad": "py待验·"}[tag]
                nm = "%s%s（%s%s）" % (pre, repo[:14], "%d站" % len(ch), "" if parts == 1 else " 第%d/%d" % (i + 1, parts))
                rows.append((nm, fn, len(ch), tag))

    json.dump({"urls": [{"name": r[0], "url": "%s/dist/py_all/%s.json" % (BASE, r[1])} for r in rows]},
              open(os.path.join(OUT, "py_all_index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    cnt = collections.Counter()
    for r in rows:
        cnt[r[3]] += r[2]
    print("仓数", len(rows), "| 站", dict(cnt), "| 合计", sum(cnt.values()))


if __name__ == "__main__":
    main()
