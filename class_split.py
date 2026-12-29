#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""class_split.py —— 按「引擎类覆盖」分仓，把缺类站点真正跑起来

为什么这样做：
  TVBox 一个仓只能挂一个 spider jar，而单 dex 硬上限 65536 个方法，
  全库 443 个包合并会到 30 万方法，压根打不进去。
  但把站按「谁能跑的类」分组，每个分组挂对应的包，就能绕开这个限制：
  20 个包各自挂一个仓，合计覆盖 95% 的 csp 站。

做法：
  1. 统计全库 csp 站各自需要的类（api=csp_XXX）
  2. 贪心挑包：每次选「能覆盖最多还没归属的站」的那个包
  3. 每个包出一个仓，仓里只放这个包能跑的站（类名按包里的真实大小写改写）
  4. 输出 dist/class_lib/*.json + dist/class_index.json
"""
import collections
import glob
import json
import os
import hashlib
import pickle
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"
PROXY = re.compile(r"^https?://(gh-proxy\.org|gh-proxy\.com|ghfast\.top|ghproxy\.net|ghproxy\.link)/", re.I)
MAX_PER = 1200


def main():
    pk = pickle.load(open(os.path.join(ROOT, ".cache", "pk.pkl"), "rb"))          # 包 -> 类集合
    pool = {p: {c.lower(): c for c in cs} for p, cs in pk.items()}
    global_all = set()
    for cs in pool.values():
        global_all |= set(cs)
    alias = {}
    ap = os.path.join(OUT, "alias.json")
    if os.path.exists(ap):
        alias = json.load(open(ap, encoding="utf-8"))

    # 收集全库 csp 站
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
            a = PROXY.sub("", str(st.get("api") or ""), count=1).strip()
            if not a.startswith("csp_"):
                continue
            k = a[4:]
            sig = (st.get("key"), st.get("name"), a)
            if sig in seen:
                continue
            seen.add(sig)
            it = dict(st)
            it["api"] = a
            it["_k"] = k.lower()
            if it["_k"] not in global_all and k in alias:
                real = alias[k]["cls"]
                it["api"] = "csp_" + real
                it["_k"] = real.lower()
            it["_repo"] = repo
            sites.append(it)
    print("全库 csp 站", len(sites))

    # 贪心分配：每轮选能覆盖最多剩余站的包
    remain = list(sites)
    assign = {}
    order = []
    while remain:
        best, bn = None, 0
        for p, cs in pool.items():
            n = sum(1 for s in remain if s["_k"] in cs)
            if n > bn:
                best, bn = p, n
        if not best or bn == 0:
            break
        cs = pool.pop(best)
        got = [s for s in remain if s["_k"] in cs]
        assign[best] = got
        order.append((best, bn))
        ids = {id(s) for s in got}
        remain = [s for s in remain if id(s) not in ids]
    print("用包", len(order), "| 已归属站", len(sites) - len(remain), "| 剩无包可跑", len(remain))

    os.makedirs(os.path.join(OUT, "class_lib"), exist_ok=True)
    rows = []
    for pi, (p, bn) in enumerate(order, 1):
        got = assign[p]
        cs = pool.get(p) or {c.lower(): c for c in pk[p]}
        # 类名改成包里真实大小写
        for s in got:
            s["api"] = "csp_" + cs.get(s["_k"], s["_k"])
        name = os.path.basename(p)
        # 仓名用该包能跑的代表站名，方便辨认
        rep = collections.Counter(s["_repo"] for s in got).most_common(1)[0][0]
        for i in range(0, len(got), MAX_PER):
            ch = [dict(x) for x in got[i:i + MAX_PER]]
            for x in ch:
                x.pop("_k", None)
                x.pop("_repo", None)
            rel0 = os.path.relpath(p, ROOT).replace(os.sep, "/")
            slug = re.sub(r"[^a-zA-Z0-9]+", "_", name)[:14].strip("_") + "_" + hashlib.md5(rel0.encode()).hexdigest()[:6]
            part = slug if len(got) <= MAX_PER else "%s_%d" % (slug, i // MAX_PER + 1)
            rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
            conf = {"spider": "%s/%s" % (BASE, rel), "sites": ch}
            json.dump(conf, open(os.path.join(OUT, "class_lib", part + ".json"), "w", encoding="utf-8"),
                      ensure_ascii=False, separators=(",", ":"))
            total_parts = (len(got) + MAX_PER - 1) // MAX_PER
            label = rep.split("__")[0][:14] or name[:12]
            nm = "类仓%d·%s（%d站）" % (pi, label, len(ch))
            if total_parts > 1:
                nm = "类仓%d·%s 第%d/%d（%d站）" % (pi, label, i // MAX_PER + 1, total_parts, len(ch))
            rows.append((nm, part, len(ch), p))

    if remain:
        ch = [dict(x) for x in remain]
        for x in ch:
            x.pop("_k", None); x.pop("_repo", None)
        anyp = order[0][0] if order else None
        conf = {"spider": "%s/%s" % (BASE, os.path.relpath(anyp, ROOT).replace(os.sep, "/")) if anyp else "",
                "sites": ch}
        json.dump(conf, open(os.path.join(OUT, "class_lib", "_rest.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, separators=(",", ":"))
        rows.append(("类仓·缺类待补（无任何包可跑，%d站）" % len(ch), "_rest", len(ch)))
        print("缺类待补仓", len(ch), "站")

    json.dump({"urls": [{"name": r[0], "url": "%s/dist/class_lib/%s.json" % (BASE, r[1])} for r in rows]},
              open(os.path.join(OUT, "class_index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("仓数", len(rows), "| 覆盖站", sum(r[2] for r in rows))
    for r in rows[:12]:
        print("  ", r[0])


if __name__ == "__main__":
    main()
