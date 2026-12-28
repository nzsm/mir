#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_engine.py —— 修坏引擎 + 修类名大小写 + 出缺类清单（不删任何站）

问题来源：
  上游配置里 api="csp_XXX" 的类名经常写错（xBPQ / Jianpian / WoGG），
  jar 里其实是 XBPQ / JianPian / Wogg —— 大小写不对就加载不到类，表现是"嗅探错误"。
  还有的仓 spider 地址已经变成广告停车页（114B），整仓爬虫都加载不了。

做法：
  1. 每个仓找出它的 spider jar，能从本地镜像拿就拿本地，拿不到才下载
  2. spider 无效（<10KB / 不是 zip）→ 从引擎池里挑「覆盖这个仓站数最多」的那个替换
  3. 逐站 api=csp_X：类在就直接留；不在但只差大小写就改写成正确类名；真没有的标 missing
  4. 输出 dist/missing_class.json / .md（按中文站名 + 缺的类），站一个都不删
"""
import collections
import glob
import json
import os
import re
import ssl
import subprocess
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "dist")
OKLIB = os.path.join(ROOT, "ok_lib")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"
UA = "Mozilla/5.0 (Linux; Android 10)"
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
PROXY = re.compile(r"^https?://(gh-proxy\.org|gh-proxy\.com|ghfast\.top|ghproxy\.net|ghproxy\.link)/", re.I)


def classes_of(path):
    if not path or not os.path.exists(path):
        return set()
    try:
        z = zipfile.ZipFile(path)
        if "classes.dex" not in z.namelist():
            return set()
        raw = z.read("classes.dex")
    except Exception:
        return set()
    return {x.decode() for x in re.findall(rb"Lcom/github/catvod/spider/([A-Za-z0-9_$]+);", raw)}


def local_of(sp):
    base = sp.split(";md5;")[0]
    own = BASE + "/"
    if base.startswith(own):
        p = base[len(own):]
        if os.path.exists(p):
            return p
    fn = base.rstrip("/").split("/")[-1]
    for root, _, fs in os.walk(os.path.join(ROOT, "mirror")):
        if fn in fs:
            return os.path.join(root, fn)
    return None


def usable(p):
    try:
        return p and os.path.getsize(p) > 10000 and zipfile.is_zipfile(p)
    except Exception:
        return False


def main():
    # 引擎池：本地所有能拿到的 jar
    pool = []
    for p in glob.glob(os.path.join(ROOT, "mirror", "**", "*.jar"), recursive=True) + \
             glob.glob(os.path.join(ROOT, "jar", "*.jar")):
        if not usable(p):
            continue
        cs = classes_of(p)
        if len(cs) >= 5:
            pool.append((p, cs))
    print("引擎池可用包", len(pool))

    rep = {}
    total_missing = collections.Counter()
    for f in sorted(glob.glob(os.path.join(OKLIB, "*", "ok.json"))):
        repo = os.path.basename(os.path.dirname(f))
        cfg = json.load(open(f, encoding="utf-8"))
        sp = str(cfg.get("spider") or "")
        lp = local_of(sp)
        ok = usable(lp)
        changed_engine = False
        if not ok:
            # 选覆盖该仓 csp 站最多的包
            need = collections.Counter()
            for st in cfg.get("sites") or []:
                a = str(st.get("api") or "")
                if a.startswith("csp_"):
                    need[a[4:]] += 1
            best, bestc = None, -1
            for p, cs in pool:
                lower = {c.lower() for c in cs}
                n = sum(v for k, v in need.items() if k in cs or k.lower() in lower)
                if n > bestc:
                    best, bestc, bestcs = p, n, cs
            if best:
                newp = os.path.relpath(best, ROOT).replace(os.sep, "/")
                sp = "%s/%s" % (BASE, newp)
                cfg["spider"] = sp
                changed_engine = True
                ok = True
                print("  %-28s 坏引擎 → 换 %s（可覆盖 %d 站）" % (repo, os.path.basename(best), bestc))

        cs = classes_of(local_of(sp)) if ok else set()
        lower = {c.lower(): c for c in cs}
        fixed_alias = 0
        stripped = 0
        missing = collections.Counter()
        miss_sites = []
        for st in cfg.get("sites") or []:
            a = str(st.get("api") or "")
            # py 地址或采集地址上的中转前缀一律剥掉，直连更快也更稳
            if a.startswith("http") and PROXY.match(a):
                st["api"] = PROXY.sub("", a, count=1)
                stripped += 1
                a = st["api"]
            if not a.startswith("csp_"):
                continue
            k = a[4:]
            if k in cs:
                continue
            real = lower.get(k.lower())
            if real:
                st["api"] = "csp_" + real
                fixed_alias += 1
            else:
                missing[k] += 1
                miss_sites.append((st.get("name") or st.get("key"), k))
                total_missing[k] += 1

        rep[repo] = {"spider": sp, "sites": len(cfg.get("sites") or []),
                     "classes": len(cs), "engine_replaced": changed_engine,
                     "alias_fixed": fixed_alias, "proxy_stripped": stripped,
                     "missing": dict(missing),
                     "missing_sites": miss_sites[:400]}
        if changed_engine or fixed_alias or stripped:
            json.dump(cfg, open(f, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        # 另存一个换过名的副本来绕开 raw CDN 的旧缓存（同一路径改了内容，raw 会一直给旧版）
        json.dump(cfg, open(os.path.join(os.path.dirname(f), "fixed.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, separators=(",", ":"))
        print("  %-28s 类%3d 站%5d 大小写修正%4d 剥中转%4d 缺类站%4d %s"
              % (repo, len(cs), len(cfg.get("sites") or []), fixed_alias, stripped,
                 len(miss_sites), "（换引擎）" if changed_engine else ""))

    json.dump(rep, open(os.path.join(OUT, "missing_class.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    lines = ["# 缺类清单（站一个没删，只标出缺哪个类）", ""]
    lines.append("| 缺的类 | 影响站数 |")
    lines.append("|---|---|")
    for k, v in total_missing.most_common(30):
        lines.append("| %s | %d |" % (k, v))
    lines.append("")
    for repo, r in rep.items():
        if not r["missing_sites"]:
            continue
        lines.append("## %s（缺类站 %d 个）" % (repo, len(r["missing_sites"])))
        byc = collections.defaultdict(list)
        for n, k in r["missing_sites"]:
            byc[k].append(n)
        for k, ns in sorted(byc.items(), key=lambda x: -len(x[1])):
            lines.append("- **%s**（%d 站）：%s" % (k, len(ns), "、".join(str(x)[:18] for x in ns[:12])))
        lines.append("")
    open(os.path.join(OUT, "missing_class.md"), "w", encoding="utf-8").write("\n".join(lines))
    print("总缺类种类", len(total_missing))


if __name__ == "__main__":
    main()
