#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""js_split_all.py —— 把全库 js（drpy2）站全量收录
NZ 的 APK 实测内置 QuickJS（libquickjs-android-wrapper.so + com.github.catvod.crawler.JsLoader），
所以 js 源可跑。相对路径（./js/x.js、./libs/drpy2.min.js）靠本地完整镜像还原成绝对地址。
输出 dist/js_all/*.json + dist/js_all_index.json
"""
import collections, glob, hashlib, json, os, posixpath, re

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"
PROXY = re.compile(r"^https?://(gh-proxy\.org|gh-proxy\.com|ghfast\.top|ghproxy\.net|ghproxy\.link)/", re.I)
MAX_PER = 1200

_cache = {}


def find_cfg_dir(repo, fname):
    """在 mirror/<repo> 下找同名配置，返回其所在相对目录"""
    k = (repo, fname)
    if k in _cache:
        return _cache[k]
    base = os.path.join(ROOT, "mirror", repo)
    hits = []
    for p in glob.glob(os.path.join(base, "**", fname), recursive=True):
        hits.append(os.path.relpath(p, os.path.join(ROOT, "mirror")).replace(os.sep, "/"))
    hits.sort(key=lambda x: (x.count("/"), len(x)))
    _cache[k] = posixpath.dirname(hits[0]) if hits else None
    return _cache[k]


_idx = {}


def build_index(repo):
    """一次性 walk 该 repo 的镜像目录，建 文件名 -> 最短路径 索引"""
    if repo in _idx:
        return _idx[repo]
    m = {}
    base = os.path.join(ROOT, "mirror", repo)
    for dp, _, fns in os.walk(base):
        for fn in fns:
            rel = os.path.relpath(os.path.join(dp, fn), ROOT).replace(os.sep, "/")
            if fn not in m or (rel.count("/"), len(rel)) < (m[fn].count("/"), len(m[fn])):
                m[fn] = rel
    _idx[repo] = m
    return m


def by_name(repo, rel):
    """兜底：在 mirror/<repo> 下按文件名找同名文件"""
    bn = posixpath.basename(rel.split("?")[0])
    p = build_index(repo).get(bn)
    if not p:
        return None
    q = rel.split("?")[1] if "?" in rel else ""
    return "%s/%s%s" % (BASE, p, ("?" + q) if q else "")


def absify(repo, fname, rel):
    """相对路径 -> 本仓 raw 绝对地址（本地存在才算成功）"""
    d = find_cfg_dir(repo, fname)
    if not d:
        return None
    path = posixpath.normpath(posixpath.join(d, rel.split("?")[0].lstrip("./")))
    if os.path.exists(os.path.join(ROOT, path)):
        q = rel.split("?")[1] if "?" in rel else ""
        return "%s/%s%s" % (BASE, path, ("?" + q) if q else "")
    return None


def main():
    sites, seen = [], set()
    stat = collections.Counter()
    for f in glob.glob(os.path.join(ROOT, "lib", "*", "*.json")):
        repo = os.path.basename(os.path.dirname(f))
        fname = os.path.basename(f)
        try:
            cfg = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for st in cfg.get("sites") or []:
            if not isinstance(st, dict) or not st.get("key"):
                continue
            a = PROXY.sub("", str(st.get("api") or ""), count=1).strip()
            e = PROXY.sub("", str(st.get("ext") or ""), count=1).strip()
            if not a.lower().split("?")[0].endswith(".js"):
                continue
            sig = (st["key"], st.get("name"), a, e)
            if sig in seen:
                continue
            seen.add(sig)
            it = dict(st)
            # api 相对路径还原
            if a.startswith("./") or a.startswith("../"):
                na = absify(repo, fname, a) or by_name(repo, a)
                if na:
                    a = na; stat["api_rel_ok"] += 1
                else:
                    stat["api_rel_fail"] += 1; continue
            it["api"] = a
            # ext 处理
            if e.startswith("http"):
                it["ext"] = e; stat["ext_http"] += 1
            elif e.startswith("./") or e.startswith("../"):
                ne = absify(repo, fname, e) or by_name(repo, e)
                if ne:
                    it["ext"] = ne; stat["ext_rel_ok"] += 1
                else:
                    it["ext"] = e; stat["ext_rel_fail"] += 1
            elif e.startswith("clan://"):
                url = e[7:]
                it["ext"] = url if url.startswith("http") else e
                stat["ext_clan"] += 1
            elif not e:
                it["ext"] = ""; stat["ext_empty"] += 1
            else:
                it["ext"] = e; stat["ext_raw"] += 1
            it["_repo"] = repo
            sites.append(it)
    print("收录 js 站", len(sites), dict(stat))

    os.makedirs(os.path.join(OUT, "js_all"), exist_ok=True)
    by = collections.defaultdict(list)
    for s in sites:
        by[s["_repo"]].append(s)
    rows = []
    for repo, lst in by.items():
        parts = (len(lst) + MAX_PER - 1) // MAX_PER
        for i in range(parts):
            ch = [dict(x) for x in lst[i * MAX_PER:(i + 1) * MAX_PER]]
            for x in ch:
                x.pop("_repo", None)
            slug = re.sub(r"[^a-zA-Z0-9]+", "_", repo)[:18].strip("_") + "_" + hashlib.md5(repo.encode()).hexdigest()[:6]
            fn = slug if parts == 1 else "%s_%d" % (slug, i + 1)
            json.dump({"sites": ch}, open(os.path.join(OUT, "js_all", fn + ".json"), "w", encoding="utf-8"),
                      ensure_ascii=False, separators=(",", ":"))
            nm = "js·%s（%d站%s）" % (repo[:16], len(ch), "" if parts == 1 else " 第%d/%d" % (i + 1, parts))
            rows.append((nm, fn, len(ch)))

    json.dump({"urls": [{"name": r[0], "url": "%s/dist/js_all/%s.json" % (BASE, r[1])} for r in rows]},
              open(os.path.join(OUT, "js_all_index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("仓数", len(rows), "| 站", sum(r[2] for r in rows))


if __name__ == "__main__":
    main()
