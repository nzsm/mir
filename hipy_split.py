#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hipy_split.py —— 把 woshishiq1/hipy-drpy2 这个"大杂烩仓"按上游入口一份一份拆开

背景：这个仓 lib 下有 84 份独立配置，最大一份 955 个可用站。
之前 s_fix 把 84 份压成一条 → 4456 站巨无霸，播放器 key 互相顶掉、列表卡。
这里改成：一份配置 = 一个仓，一仓一条入口，各自继承自己的顶层引擎。

输出：
  dist/hipy/<slug>.json     每个入口一份单仓配置
  dist/hipy_index.json      多仓入口（一仓一条，中文名带站数）
"""
import glob
import json
import os
import re
import urllib.parse

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "dist")
SUB = os.path.join(OUT, "hipy")
SRC = os.path.join(ROOT, "lib", "woshishiq1__hipy-drpy2")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"

NEED_EXT = {"csp_XBPQ", "csp_xBPQ", "csp_XYQHiker", "csp_XPath", "csp_XPathMacFilter",
            "csp_AppYsV2", "csp_XBiubiu", "csp_AppGet", "csp_XBPQParser", "csp_LiteApple",
            "csp_AppQi", "csp_AppDrama", "csp_GM", "csp_Push", "csp_Wobg", "csp_kongbai"}
SKIP = ("github.com", "githubusercontent.com", "gh-proxy", "ghfast", "moeyy",
        "gcdn.mirr", "127.0.0.1", "localhost", "workers.dev", "vercel.app",
        "netlify.app", "gitlab", "gitee.com", "jsdelivr", "unpkg.com",
        "agit.ai", "catbox.n13.club", "goorm.io", "cdn.jsdelivr")

# 给仓起中文名用的特征词（按命中数取前两个）
TAGS = ["央视", "豆瓣", "体育", "网盘", "短剧", "动漫", "直播", "音乐", "影视", "纪录"]


def host_of(st):
    ext, api = st.get("ext"), str(st.get("api", ""))
    u = ""
    if isinstance(ext, str):
        e = ext.strip()
        if e.startswith("http"):
            u = e
        elif e.startswith("//"):
            u = "https:" + e
    if not u and api.startswith("http"):
        u = api
    return (urllib.parse.urlparse(u).netloc or "").lower()


def is_py(e):
    return isinstance(e, str) and (e.strip().lower().endswith(".py") or "/py/" in e)


def slug_of(fn):
    s = re.sub(r"[^a-zA-Z0-9]+", "_", fn).strip("_").lower()
    return (s[:28] or "c")


def main():
    fail = set(json.load(open(os.path.join(OUT, "domain_dns.json"), encoding="utf-8"))["dns_fail"])
    os.makedirs(SUB, exist_ok=True)
    rows, skipped = [], 0

    for f in sorted(glob.glob(os.path.join(SRC, "*.json"))):
        fn = os.path.basename(f)[:-5]
        try:
            cfg = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        top = cfg.get("spider") or ""
        sites, seen = [], set()
        for st in cfg.get("sites") or []:
            if not isinstance(st, dict) or not st.get("key"):
                continue
            api, ext, h = str(st.get("api", "")), st.get("ext"), host_of(st)
            if is_py(ext):
                continue
            if h and h in fail and not any(s in h for s in SKIP):
                continue
            if api in NEED_EXT and not (isinstance(ext, str) and ext.strip()):
                continue
            spv = st.get("spider") or top
            if not spv or "127.0.0.1" in spv or spv.startswith(("./", "assets", "file:")):
                continue
            sig = (st.get("key"), st.get("name"))
            if sig in seen:
                continue
            seen.add(sig)
            it = dict(st)
            if not it.get("spider"):
                it["spider"] = spv
            sites.append(it)

        if len(sites) < 10:
            skipped += 1
            continue

        names = [str(s.get("name") or "") for s in sites]
        tag = max(TAGS, key=lambda t: sum(1 for n in names if t in n))
        slug = slug_of(fn)
        # 一个仓最多 400 站，超出就分片，避免列表卡顿
        chunks = [sites[i:i + 400] for i in range(0, len(sites), 400)]
        for i, ch in enumerate(chunks):
            part = slug if len(chunks) == 1 else "%s_%d" % (slug, i + 1)
            name = "%s·%s（%d站）" % (tag, fn[:10], len(ch))
            if len(chunks) > 1:
                name = "%s·%s 第%d/%d（%d站）" % (tag, fn[:8], i + 1, len(chunks), len(ch))
            conf = {"spider": top, "sites": ch}
            json.dump(conf, open(os.path.join(SUB, part + ".json"), "w", encoding="utf-8"),
                      ensure_ascii=False, separators=(",", ":"))
            rows.append({"name": name, "url": "%s/dist/hipy/%s.json" % (BASE, part), "n": len(ch)})

    rows.sort(key=lambda x: -x["n"])
    json.dump({"urls": [{"name": r["name"], "url": r["url"]} for r in rows]},
              open(os.path.join(OUT, "hipy_index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    print("生成仓数", len(rows), "| 跳过(<10站)", skipped, "| 站合计", sum(r["n"] for r in rows))
    for r in rows[:10]:
        print("  %-32s %4d 站  hipy/%s" % (r["name"], r["n"], r["url"].split("/")[-1]))


if __name__ == "__main__":
    main()
