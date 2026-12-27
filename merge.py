#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
多层库合并器：把镜像池里各上游仓的配置，合成「库 → 仓 → 引擎配置 → 站点」的多层结构。

输入：dist/index.json（mirror.mjs 生成）、mirror/（原文）、fixed/（已绝对化的修正版）
输出：
  lib/<owner>__<repo>/index.json      第二层：该仓的引擎清单（本身就是一份多仓列表）
  lib/<owner>__<repo>/<slug>-<n>.json 第三层：同引擎的站点合并去重，单份 ≤ PAGE 个站
  dist/multi.json                     第一层：总库，仓 → 该仓 index.json
  dist/multi.txt                      同上，纯链接

规则：
  - 只合并不执行、不筛源，站点字段原样保留（key/type/api/ext 一个不改）
  - 同 key 站点只留第一次出现的（先处理站点多的配置，好配置占位）
  - 引擎按 jar 文件内容 md5 归并：同一份 jar 出现十个路径也只算一个引擎
  - 相对路径：优先用 fixed/ 里已绝对化的版本；没有 fixed 就用原文（原文里本来就没相对路径）
"""
import json, os, re, sys, hashlib, collections

ROOT = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(ROOT, "dist", "index.json")
LIB = os.path.join(ROOT, "lib")
OUT = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"
HEALTH = os.path.join("fixed_health", "lib")   # health.py 产出的修复版；存在则优先用


def lib_url(d, fn):
    """仓文件地址：有体检修复版就指修复版，否则指原件"""
    if os.path.isfile(os.path.join(HEALTH, d, fn)):
        return f"{BASE}/fixed_health/lib/{d}/{fn}"
    return f"{BASE}/lib/{d}/{fn}"
PAGE = 1200          # 单份配置最多多少站（多了播放器搜索会明显变慢）
MIN_GROUP = 1        # 一组至少几个站才出配置

def loose_json(text):
    """容错解析：标准 JSON → 去注释/尾逗号 → 抽 {...} 区块；本级只做文本处理，不执行任何脚本"""
    try:
        return json.loads(text)
    except Exception:
        pass
    t = re.sub(r'^\s*//.*$', '', text, flags=re.M)
    t = re.sub(r'/\*.*?\*/', '', t, flags=re.S)
    t = re.sub(r',\s*([}\]])', r'\1', t)
    t = t.replace('\t', ' ')
    try:
        return json.loads(t)
    except Exception:
        pass
    # 兜底：抽出 "sites": [ ... ] 里的每个 {...} 单独解析
    m = re.search(r'"sites"\s*:\s*\[', t)
    if not m:
        return None
    i = m.end() - 1
    depth, start = 0, i
    end = -1
    while i < len(t):
        c = t[i]
        if c == '[':
            depth += 1
        elif c == ']':
            depth -= 1
            if depth == 0:
                end = i + 1
                break
        i += 1
    if end < 0:
        return None
    body = t[start + 1:end - 1]
    objs, depth, cur = [], 0, []
    for c in body:
        if c == '{':
            depth += 1
        if depth > 0:
            cur.append(c)
        if c == '}':
            depth -= 1
            if depth == 0:
                objs.append("".join(cur)); cur = []
    sites = []
    for o in objs:
        try:
            sites.append(json.loads(re.sub(r',\s*}', '}', o)))
        except Exception:
            continue
    return {"sites": sites} if sites else None

def is_abs(v):
    return isinstance(v, str) and "://" in v

def engine_key(spider):
    """引擎身份：把 spider 地址落到的本地文件算 md5；不同路径同一份 jar = 同一个引擎"""
    if not spider:
        return ("direct", "JSON 接口")
    p = spider.split(";")[0].strip()
    name = p.split("/")[-1]
    name = re.sub(r'%[0-9A-Fa-f]{2}', '', name) or "engine"
    rel = None
    m = re.search(r'/main/mirror/(.+)$', p)
    if m:
        from urllib.parse import unquote
        rel = unquote(m.group(1)).split("?")[0]
    if rel:
        f = os.path.join(ROOT, "mirror", rel)
        if os.path.exists(f):
            h = hashlib.md5(open(f, "rb").read()).hexdigest()[:8]
            return (h, name)
    return (hashlib.md5(p.encode()).hexdigest()[:8], name)

def main():
    idx = json.load(open(INDEX, encoding="utf-8"))
    items = [i for i in idx["items"]
             if i.get("role") != "dep" and i.get("status") == "active" and i.get("kind") == "main"]
    items.sort(key=lambda i: -(i.get("size") or 0))

    # repo -> engine -> {spider, sites:[], lives:{}}
    buckets = collections.defaultdict(lambda: collections.defaultdict(dict))
    parsed = failed = 0
    skipped_nospider = 0

    for it in items:
        d = it["repo"].replace("/", "__")
        fp = os.path.join(ROOT, "fixed", d, it["path"])
        if not os.path.exists(fp):
            fp = os.path.join(ROOT, "mirror", d, it["path"])
        if not os.path.exists(fp):
            continue
        try:
            text = open(fp, encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        j = loose_json(text)
        if not isinstance(j, dict):
            failed += 1
            continue
        sites = [s for s in (j.get("sites") or []) if isinstance(s, dict) and s.get("key")]
        if not sites and not j.get("lives"):
            continue
        parsed += 1
        spider = (j.get("spider") or "").strip()
        # 没 spider 又全是 csp(type 3) 的站，没有引擎跑不起来，不打进库
        if not spider:
            keep = [s for s in sites if str(s.get("type")) != "3"]
            skipped_nospider += len(sites) - len(keep)
            sites = keep
            if not sites and not j.get("lives"):
                continue
        gk, gname = engine_key(spider)
        b = buckets[it["repo"]][gk]
        if not b:
            b.update({"spider": spider, "name": gname, "sites": [], "seen": set(), "lives": {}})
        for s in sites:
            k = str(s["key"])
            if k in b["seen"]:
                continue
            b["seen"].add(k)
            b["sites"].append(s)
        for l in (j.get("lives") or []):
            if isinstance(l, dict) and l.get("url") and l["url"] not in b["lives"]:
                b["lives"][l["url"]] = l

    os.makedirs(LIB, exist_ok=True)
    multi = []       # 一层多仓：每仓一个主引擎配置（站点最多的那份），点进去直接是站点
    multi_full = []  # 一层多仓：每仓每个引擎（全量，一条不落）
    total_files = total_sites = 0

    for repo, engines in sorted(buckets.items(), key=lambda x: -sum(len(b["sites"]) for b in x[1].values())):
        d = repo.replace("/", "__")
        outdir = os.path.join(LIB, d)
        os.makedirs(outdir, exist_ok=True)
        rows = []
        for gk, b in sorted(engines.items(), key=lambda x: -len(x[1]["sites"])):
            sites = b["sites"]
            if len(sites) < MIN_GROUP:
                continue
            pages = [sites[i:i + PAGE] for i in range(0, len(sites), PAGE)]
            for n, page in enumerate(pages, 1):
                cfg = {"spider": b["spider"]}
                if n == 1 and b["lives"]:
                    cfg["lives"] = list(b["lives"].values())
                cfg["sites"] = page
                slug = "json" if gk == "direct" else (re.sub(r'[^A-Za-z0-9_.-]', '', b["name"].rsplit(".", 1)[0])[:24] or "e" + gk)
                fn = f"{slug}-{gk}-{n}.json"
                p = os.path.join(outdir, fn)
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(cfg, f, ensure_ascii=False, separators=(",", ":"))
                total_files += 1
                total_sites += len(page)
                label = b["name"] + ("" if len(pages) == 1 else f" {n}/{len(pages)}")
                rows.append({"name": label, "url": lib_url(d, fn), "count": len(page)})
        rows.sort(key=lambda r: -r["count"])
        if not rows:
            continue
        with open(os.path.join(outdir, "index.json"), "w", encoding="utf-8") as f:
            json.dump({"urls": [{"name": r["name"], "url": r["url"]} for r in rows]}, f, ensure_ascii=False, indent=1)
        short = repo.split("/")[-1]
        multi.append({
            "name": f'{short}（{rows[0]["count"]} 站）',
            "url": rows[0]["url"],
            "repo": repo, "engines": len(rows),
            "sites": sum(r["count"] for r in rows),
            "index": lib_url(d, "index.json"),
        })
        multi_full.extend({"name": f"{short} · {r['name']}", "url": r["url"], "repo": repo} for r in rows)

    # 自己重写的独立站（不在上游镜像里），作为两个仓挂到总库最前面
    extra_barns = [
        {"name": "加固重写（2 站）", "url": f"{BASE}/dist/gwr.json"},
        {"name": "麻雀（1 站）", "url": f"{BASE}/dist/mqtv.json"},
    ]
    multi_urls = [{"name": m["name"], "url": m["url"]} for m in multi] + extra_barns

    with open(os.path.join(OUT, "multi.json"), "w", encoding="utf-8") as f:
        json.dump({"urls": multi_urls}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "multi_full.json"), "w", encoding="utf-8") as f:
        json.dump({"urls": [{"name": m["name"], "url": m["url"]} for m in multi_full]}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "multi.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(x["url"] for x in multi_urls) + "\n")
    with open(os.path.join(OUT, "multi_stat.json"), "w", encoding="utf-8") as f:
        json.dump({"barns": len(multi), "configs": total_files, "sites": total_sites,
                   "parsed": parsed, "unparsable": failed, "dropped_nospider": skipped_nospider,
                   "detail": multi}, f, ensure_ascii=False, indent=1)

    print(f"解析成功 {parsed} 份，解析不了 {failed} 份，丢掉无引擎的 csp 站 {skipped_nospider} 个")
    print(f"库：{len(multi)} 个仓 / {total_files} 份引擎配置 / {total_sites} 个站点（去重后）")
    for m in multi:
        print(f"  {m['repo']:<24} {m['engines']:>3} 引擎  {m['sites']:>6} 站  主配置 {m['name']}")

if __name__ == "__main__":
    main()
