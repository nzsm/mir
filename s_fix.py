#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""s_fix.py —— 站点级修：补 ext、标死链、剔 PY，并另出一份"只含实测能开"的干净入口 multi_ok.json

不删任何源：
  lib/            原样不动（全量）
  fixed_ok/lib/   只写有修补的配置（补了 ext 的）
  dist/multi_ok.json  干净入口，只放域名实测活的站

判定依据：
  dist/domain_dns.json   DNS 解析失败 = 域名真注销（铁证）
  dist/domain_alive.json 真打到 200/30x 的域名
"""
import glob
import json
import os
import re
import urllib.parse

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "dist")
OKLIB = os.path.join(ROOT, "ok_lib")
PAGE = 5000          # 一个仓一份，不再按站数切片；只有极端大仓才兜底拆
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"

# 这些引擎完全依赖 ext 里的规则，没 ext 就是空壳
NEED_EXT = {"csp_XBPQ", "csp_xBPQ", "csp_XYQHiker", "csp_XPath", "csp_XPathMacFilter",
            "csp_AppYsV2", "csp_XBiubiu", "csp_AppGet", "csp_XBPQParser", "csp_LiteApple",
            "csp_AppQi", "csp_AppDrama", "csp_GM", "csp_Push", "csp_Wobg", "csp_kongbai"}
SKIP_HOST = ("github.com", "githubusercontent.com", "gh-proxy", "ghfast", "moeyy",
             "gcdn.mirr", "127.0.0.1", "localhost", "workers.dev", "vercel.app",
             "netlify.app", "gitlab", "gitee.com", "jsdelivr", "unpkg.com",
             "agit.ai", "catbox.n13.club", "goorm.io", "cdn.jsdelivr")


def host_of(st):
    ext = st.get("ext")
    api = str(st.get("api", ""))
    u = ""
    if isinstance(ext, str):
        e = ext.strip()
        if e.startswith("http"):
            u = e
        elif e.startswith("//"):
            u = "https:" + e
        elif e.startswith("{"):
            try:
                d = json.loads(e)
                for k in ("主页url", "url", "homeUrl", "host"):
                    if isinstance(d.get(k), str) and d[k].startswith("http"):
                        u = d[k]
                        break
            except Exception:
                pass
    if not u and api.startswith("http"):
        u = api
    return (urllib.parse.urlparse(u).netloc or "").lower() if u else ""


def is_py(ext):
    return isinstance(ext, str) and (ext.strip().lower().endswith(".py") or "/py/" in ext)


def main():
    dns = json.load(open(os.path.join(OUT, "domain_dns.json"), encoding="utf-8"))
    alive = set(json.load(open(os.path.join(OUT, "domain_alive.json"), encoding="utf-8"))["alive"])
    dns_fail = set(dns["dns_fail"])

    # 1) 建 ext 索引：同一个站可能在别的配置里带着完整规则
    by_key, by_name, by_host = {}, {}, {}
    files = sorted(glob.glob(os.path.join(ROOT, "lib", "*", "*.json")))
    for f in files:
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for st in d.get("sites", []):
            ext = st.get("ext")
            if not (isinstance(ext, str) and ext.strip()):
                continue
            k = st.get("key") or ""
            n = st.get("name") or ""
            h = host_of(st)
            if k:
                by_key.setdefault(k, ext)
            if n:
                by_name.setdefault(n, ext)
            if h:
                by_host.setdefault(h, ext)

    stat = {"total": 0, "ok": 0, "dead_dns": 0, "py": 0, "no_ext": 0,
            "ext_patched": 0, "unverified": 0, "no_spider": 0, "bad_engine": 0}
    patched = {}          # 仓目录 -> {文件名: 内容}
    ok_sites = []         # 能进干净入口的站
    seen = set()

    for f in files:
        d = os.path.dirname(f).split(os.sep)[-1]
        fn = os.path.basename(f)
        try:
            cfg = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        top_spider = cfg.get("spider") or ""
        changed = False
        for st in cfg.get("sites", []):
            stat["total"] += 1
            api = str(st.get("api", ""))
            ext = st.get("ext")
            h = host_of(st)

            if is_py(ext):
                stat["py"] += 1
                continue
            if h and h in dns_fail and not any(s in h for s in SKIP_HOST):
                stat["dead_dns"] += 1
                continue
            if api in NEED_EXT and not (isinstance(ext, str) and ext.strip()):
                k = st.get("key") or ""
                n = st.get("name") or ""
                guess = by_key.get(k) or by_name.get(n) or (by_host.get(h) if h else None)
                if guess:
                    st["ext"] = guess
                    stat["ext_patched"] += 1
                    changed = True
                else:
                    stat["no_ext"] += 1
                    continue

            # 有 spider 才能跑
            spv = st.get("spider") or top_spider
            if not spv:
                stat["no_spider"] += 1
                continue
            # 指向本机 9978 或相对路径的引擎，播放器拉不到（仓里没有那个文件）
            if ("127.0.0.1" in spv or spv.startswith("./") or spv.startswith("assets")
                    or spv.startswith("file:")):
                stat["bad_engine"] += 1
                continue

            host_alive = (not h) or any(s in h for s in SKIP_HOST) or (h in alive)
            if h and not host_alive and h not in dns_fail:
                stat["unverified"] += 1
                continue
            stat["ok"] += 1
            sig = (st.get("key"), st.get("name"))
            if sig in seen:
                continue
            seen.add(sig)
            ok_sites.append((d, st, top_spider, fn))

        if changed:
            patched.setdefault(d, {})[fn] = cfg

    # 2) 写修补版（不动 lib）
    for d, items in patched.items():
        target = os.path.join(ROOT, "fixed_ok", "lib", d)
        os.makedirs(target, exist_ok=True)
        for fn, cfg in items.items():
            json.dump(cfg, open(os.path.join(target, fn), "w", encoding="utf-8"),
                      ensure_ascii=False, separators=(",", ":"))

    # 3) 干净入口：按 仓 → 引擎 分片
    # 全部合并后再切 1200 一片：站自带 spider 字段，跨引擎混排也能跑
    common = ""
    cnt = {}
    for d, st, top_spider, fn in ok_sites:
        sp = st.get("spider") or top_spider
        cnt[sp] = cnt.get(sp, 0) + 1
    if cnt:
        common = max(cnt, key=cnt.get)

    # 同引擎的站排在一起：切片时只有换引擎的第一个站要带 spider 字段
    grouped = sorted(ok_sites, key=lambda x: str(x[1].get("spider") or x[2]))
    rows = []
    for d, st, top_spider, fn in grouped:
        it = dict(st)
        it["_sp"] = st.get("spider") or top_spider
        it["_d"] = d
        rows.append(it)

    # key 去重：上游大量站共用同 key，播放器按 key 索引会互相覆盖 → 表现为"打开有分类没内容"
    used = set()
    for it in rows:
        k = str(it.get("key") or "")
        if k in used:
            n = 2
            while f"{k}_{n}" in used:
                n += 1
            it["key"] = f"{k}_{n}"
            used.add(it["key"])
            stat["key_fixed"] = stat.get("key_fixed", 0) + 1
        else:
            used.add(k)

    def write_repo(d, items, prefix):
        """一个仓一份：仓名保持原样，站多的仓才切片（标的 1/2 页）"""
        label = d.split("__")[-1]
        cnt = {}
        for it in items:
            cnt[it["_sp"]] = cnt.get(it["_sp"], 0) + 1
        head = max(cnt, key=cnt.get)
        out = []
        pages = [items[i:i + PAGE] for i in range(0, len(items), PAGE)]
        for i, chunk in enumerate(pages, 1):
            page = []
            for it in chunk:
                it = dict(it)
                sp = it.pop("_sp")
                it.pop("_d", None)
                if sp != head:
                    it["spider"] = sp
                page.append(it)
            fn = f"{prefix}.json" if len(pages) == 1 else f"{prefix}-{i}.json"
            pdir = os.path.join(OKLIB, d)
            os.makedirs(pdir, exist_ok=True)
            json.dump({"spider": head, "sites": page},
                      open(os.path.join(pdir, fn), "w", encoding="utf-8"),
                      ensure_ascii=False, separators=(",", ":"))
            nm = label if len(pages) == 1 else f"{label}（{len(items)}站 第{i}/{len(pages)}页）"
            if len(pages) == 1:
                nm = f"{label}（{len(items)}站）"
            out.append({"name": nm, "url": f"{BASE}/ok_lib/{d}/{fn}"})
        return out

    # 按仓聚合：跟着 multi.json 的 10 条走，第 1 条就是大仓，不会一进来看到小仓
    repos = {}
    for it in rows:
        repos.setdefault(it["_d"], []).append(it)
    multi = []
    for d, items in sorted(repos.items(), key=lambda x: -len(x[1])):
        multi.extend(write_repo(d, items, "ok"))
    json.dump({"urls": multi}, open(os.path.join(OUT, "multi_ok.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    open(os.path.join(OUT, "multi_ok.txt"), "w", encoding="utf-8").write(
        "\n".join(m["url"] for m in multi))

    # 最稳版：仓内只留本仓引擎包（不依赖第三方服务器）
    smulti = []
    for d, items in sorted(repos.items(), key=lambda x: -len(x[1])):
        keep = [it for it in items if str(it["_sp"]).startswith(BASE)]
        if keep:
            smulti.extend(write_repo(d, keep, "safe"))
    # 两个自建仓（加固重写 / 麻雀）跟着排在最后，别丢
    extras = {"gwr.json": "加固重写", "mqtv.json": "麻雀", "qie.json": "企鹅体育", "cctv.json": "央视片库"}
    for extra, nm in extras.items():
        if os.path.isfile(os.path.join(OUT, extra)):
            smulti.append({"name": f"{nm}", "url": f"{BASE}/dist/{extra}"})
            multi.append({"name": f"{nm}", "url": f"{BASE}/dist/{extra}"})
    json.dump({"urls": multi}, open(os.path.join(OUT, "multi_ok.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump({"urls": smulti}, open(os.path.join(OUT, "multi_safe.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    open(os.path.join(OUT, "multi_ok.txt"), "w", encoding="utf-8").write(
        "\n".join(m["url"] for m in multi))
    open(os.path.join(OUT, "multi_safe.txt"), "w", encoding="utf-8").write(
        "\n".join(m["url"] for m in smulti))
    print(f"干净入口：{len(multi)} 条 → dist/multi_ok.json")
    print(f"最稳入口：{len(smulti)} 条 → dist/multi_safe.json")

    json.dump(stat, open(os.path.join(OUT, "ok_summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps(stat, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
