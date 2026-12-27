#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
health.py —— 全库体检 + 修复，产出 dist/status.json

体检项（每个站点一条结果）：
  ok         引擎类在、规则能解析（或本来就不需要规则）
  no-class   站点声明的 csp_XXX 类，在它指向的 jar 里找不到
  no-rule    ext 是规则 JSON，但解析失败
  no-target  规则里的目标站全部不可达（站点可能换域名，下轮重试）
  needs-ext  规则型站点（csp_XBPQ 等）却完全没有 ext

修复动作（写进 fixed/，不动 lib/ 原件，避免被上游同步覆盖）：
  1. 配置顶层缺 spider 时，从该配置内部的 site.spider 提上来补充
  2. csp_XXX 站缺类 → 改指向真正含该类、且类数最全的 jar
  3. ext 以 ./ 或 assets:// 开头的相对规则 → 读取文件内容直接内联进 ext
  4. ext 末尾的 ;md5;... 去掉、做 URL decode 后再尝试解析

用法：
  python3 health.py            # 类检查 + ext 内联 + 规则解析（秒级）
  python3 health.py --probe    # 额外做目标站可达性探测（按域名去重，几十分钟）
"""
import glob
import json
import os
import re
import sys
import urllib.parse
import zipfile
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = "https://raw.githubusercontent.com/nzsm/mir/main/"
CLS_RE = re.compile(rb"Lcom/github/catvod/spider/[A-Za-z0-9_$]+;")
SPIDER_PKG = "com/github/catvod/spider/"


# ---------------------------------------------------------------- jar 类索引
def jar_classes(path):
    """读 jar 内所有 .dex 的常量池，抽出 spider 包下的类名"""
    out = set()
    try:
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if n.endswith(".dex"):
                    for m in CLS_RE.findall(z.read(n)):
                        out.add(m[1:-1].decode())
    except Exception:
        pass
    return out


def build_engine_index():
    """所有本地 jar → 类集合；地址 → 本地文件的反查表"""
    idx = {}
    for p in glob.glob(os.path.join(ROOT, "mirror", "**", "*.jar"), recursive=True):
        idx[os.path.relpath(p, ROOT)] = jar_classes(p)
    for p in glob.glob(os.path.join(ROOT, "jar", "*.jar")):
        idx[os.path.relpath(p, ROOT)] = jar_classes(p)
    return idx


def local_path_of(spider, root=ROOT):
    """把 spider 地址映射回本地文件；外部 jar 返回 None"""
    if not spider:
        return None
    p = spider.split(";")[0].strip()
    if not p:
        return None
    if p.startswith(RAW):
        p = p[len(RAW):]
    elif p.startswith("https://raw.githubusercontent.com/"):
        parts = p.split("/")
        if len(parts) >= 6 and parts[3] == "nzsm" and parts[4] == "mir":
            p = "/".join(parts[6:])
        else:
            return None
    elif p.startswith("http"):
        return None
    p = p.split("?")[0].lstrip("./")
    f = os.path.join(root, p)
    return f if os.path.isfile(f) else None


# ---------------------------------------------------------------- ext 处理
def strip_md5(ext):
    return ext.split(";md5;")[0].strip()


def url_decode(s):
    try:
        return urllib.parse.unquote(s)
    except Exception:
        return s


def resolve_ext_file(ext, cfg_dir, root=ROOT):
    """ext 是相对规则文件 → 找到真实文件"""
    p = strip_md5(ext)
    if p.startswith("assets://"):
        p = p[len("assets://"):].lstrip("/")
        for base in (os.path.join(root, "assets"), root):
            f = os.path.join(base, p)
            if os.path.isfile(f):
                return f
        return None
    if p.startswith("./") or p.startswith("../"):
        for base in (cfg_dir, root):
            f = os.path.normpath(os.path.join(base, p))
            if os.path.isfile(f):
                return f
    return None


LOOKS_RULE = re.compile(r'"[^"]{1,20}"\s*:\s*"', re.S)


def parse_rule(ext):
    """ext → (规则 dict 或 None)。能解析返回 dict，明显不是规则返回 'plain'"""
    s = url_decode(strip_md5(ext))
    if not s:
        return None
    if not s.lstrip().startswith("{"):
        return "plain"
    try:
        d = json.loads(s)
        return d if isinstance(d, dict) else "plain"
    except Exception:
        return None


RULE_APIS = ("csp_XBPQ", "csp_XYQHiker", "csp_AppYsV2", "csp_AppGet",
             "csp_XBiubiu", "csp_Config", "csp_Wogg", "csp_AppYush")


def rule_host(rule):
    """规则里的目标站 host"""
    for k in ("主页url", "url", "baseUrl", "首页", "homeUrl"):
        v = rule.get(k)
        if isinstance(v, str) and v.startswith("http"):
            return urllib.parse.urlparse(v).netloc
    return None


# ---------------------------------------------------------------- 主流程
def main():
    probe = "--probe" in sys.argv
    engines = build_engine_index()
    print(f"引擎包 {len(engines)} 个，其中含 XBPQ 类 "
          f"{sum(1 for c in engines.values() if SPIDER_PKG + 'XBPQ' in c)} 个")

    # 每类可选的最佳引擎：类数最多者优先（自建 jar 排最前，保证稳定）
    prefer = {}
    for api in RULE_APIS:
        cls = SPIDER_PKG + api[4:]
        cands = [(p, c) for p, c in engines.items() if cls in c]
        cands.sort(key=lambda x: (0 if x[0].startswith("jar/") else 1, -len(x[1])))
        prefer[api] = cands[0][0] if cands else None
        print(f"  {api:14s} 可用引擎 {len(cands):3d} 个 → 首选 {prefer[api]}")

    # 每轮重来：清掉上一轮的修复版，避免上游已变、修复版还停在上次
    import shutil as _sh
    _fh = os.path.join(ROOT, "fixed_health")
    if os.path.isdir(_fh):
        _sh.rmtree(_fh)

    cfgs = sorted(glob.glob(os.path.join(ROOT, "lib", "*", "*.json")))
    cfgs += [os.path.join(ROOT, "dist", n) for n in
             ("gwr.json", "mqtv.json", "zxzjhd.json", "au325.json")
             if os.path.isfile(os.path.join(ROOT, "dist", n))]

    status = {}
    stat = Counter()
    host_of_site = {}          # site_key -> host（供 --probe 用）
    fixes = defaultdict(lambda: {"sites": {}})

    for cfg in cfgs:
        rel = os.path.relpath(cfg, ROOT)
        try:
            d = json.load(open(cfg, encoding="utf-8"))
        except Exception as e:
            print(f"!! 配置本身解析失败 {rel}: {e}")
            continue
        cfg_dir = os.path.dirname(cfg)
        spider = (d.get("spider") or "").strip()
        sites = d.get("sites") or []

        # 1) 顶层缺 spider → 从站内自带的 spider 提上来
        if not spider:
            for s in sites:
                if s.get("spider"):
                    spider = s["spider"].strip()
                    fixes[rel]["spider"] = spider
                    break

        jar = local_path_of(spider)
        if jar:
            k = os.path.relpath(jar, ROOT)
            if k not in engines:                 # 非 .jar 后缀的引擎包（.txt/.jpg/.png）现场解析
                engines[k] = jar_classes(jar)
            classes = engines[k]
        else:
            classes = set()

        for s in sites:
            key = s.get("key") or s.get("name") or "?"
            api = (s.get("api") or "").strip()
            ext = s.get("ext")
            row = {"cfg": rel, "name": s.get("name"), "api": api}
            verdicts = []

            # 2) 类是否存在
            if api.startswith("csp_") and re.fullmatch(r"csp_[A-Za-z0-9_]+", api):
                cls = SPIDER_PKG + api[4:]
                if not classes:
                    if jar:
                        verdicts.append("no-class")
                        row["why"] = "引擎包内无该类且无可用替代"
                    else:
                        verdicts.append("unknown")
                        row["why"] = "引擎包在外部仓库/中转，本地无法验证"
                elif cls not in classes:
                    verdicts.append("no-class")
                    row["why"] = f"jar 内无 {api[4:]}"
                    alt = prefer.get(api)
                    if alt:
                        url = RAW + (alt.replace("jar/xbpq.jar", "jar/xbpq.txt")
                                       .replace("jar/mq.jar", "jar/mq.txt"))
                        fixes[rel]["sites"][key] = {"api": api, "spider_to": url}
                        row["fix"] = f"该站单独改指 {alt}（不动同配置其他站）"
                else:
                    verdicts.append("ok")
            else:
                verdicts.append("ok")

            # 3) 规则 ext：内联 / 解析
            if isinstance(ext, str) and ext.strip():
                e = ext.strip()
                e_nomd5 = strip_md5(e)
                if e_nomd5.startswith("./") or e_nomd5.startswith("../") or e.startswith("assets://"):
                    f = resolve_ext_file(e, cfg_dir)
                    if not f:
                        verdicts.append("no-rule")
                        row["why2"] = "ext 指向的规则文件不存在"
                    else:
                        size = os.path.getsize(f)
                        if 20 <= size <= 200 * 1024:
                            body = open(f, encoding="utf-8", errors="ignore").read()
                            rule = parse_rule(body)
                            if rule and rule != "plain":
                                clean = url_decode(strip_md5(body))
                                fixes[rel]["sites"].setdefault(key, {})["ext"] = clean
                                verdicts.append("needs-ext→已内联")
                                if rule_host(rule):
                                    host_of_site[key] = rule_host(rule)
                            else:
                                verdicts.append("no-rule")
                                row["why2"] = "内联后规则解析失败"
                        else:
                            verdicts.append("needs-ext")
                            row["why2"] = f"规则文件 {size} 字节，超出内联范围"
                else:
                    rule = parse_rule(e)
                    if rule == "plain":
                        pass
                    elif rule is None:
                        if LOOKS_RULE.search(e_nomd5[:200]):
                            verdicts.append("no-rule")
                            row["why2"] = "ext 声明是规则但解析失败"
                    else:
                        if rule_host(rule):
                            host_of_site[key] = rule_host(rule)
            elif api in RULE_APIS:
                verdicts.append("needs-ext")
                row["why2"] = "规则型站点但没有 ext"

            row["status"] = verdicts
            status[f"{rel}::{key}"] = row
            for v in verdicts:
                stat[v.split("→")[0]] += 1

    # 4) 可选：目标站可达性（按域名去重）
    if probe and host_of_site:
        import concurrent.futures as cf
        import urllib.request
        hosts = sorted(set(host_of_site.values()))
        print(f"\n探测 {len(hosts)} 个去重域名（并发 10，超时 6s）…")

        def alive(h):
            for scheme in ("https", "http"):
                try:
                    req = urllib.request.Request(f"{scheme}://{h}/", headers={
                        "User-Agent": "Mozilla/5.0 (Linux; Android 10)"})
                    with urllib.request.urlopen(req, timeout=6) as r:
                        if r.status < 500:
                            return h, True
                except Exception:
                    continue
            return h, False

        with cf.ThreadPoolExecutor(max_workers=10) as ex:
            res = dict(ex.map(alive, hosts))
        dead = {h for h, ok in res.items() if not ok}
        print(f"不可达域名 {len(dead)}/{len(hosts)}")
        for key, h in host_of_site.items():
            if h in dead:
                for kk, row in status.items():
                    if kk.endswith("::" + key):
                        row["status"] = [x for x in row["status"] if x != "ok"] + ["no-target"]
                        row["why3"] = f"目标 {h} 不可达"
        stat = Counter(v.split("→")[0] for row in status.values() for v in row["status"])

    # 5) 写出修复版配置（只写有改动的，保持原目录层级）
    out_files = []
    for rel, fx in fixes.items():
        src = os.path.join(ROOT, rel)
        d = json.load(open(src, encoding="utf-8"))
        changed = False
        if fx.get("spider"):
            d["spider"] = fx["spider"]
            changed = True
        for s in d.get("sites") or []:
            key = s.get("key") or s.get("name")
            fx_s = fx["sites"].get(key)
            if not fx_s:
                continue
            if fx_s.get("ext"):
                s["ext"] = fx_s["ext"]
                changed = True
            if fx_s.get("spider_to"):
                # site 级覆盖：只影响这一个站，同配置其他站不受牵连
                s["jar"] = fx_s["spider_to"]
                s["spider"] = fx_s["spider_to"]
                changed = True
        if not changed:
            continue
        dst = os.path.join(ROOT, "fixed_health", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        json.dump(d, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        out_files.append(dst)

    # 被修过的仓：整组文件一起复制进 fixed_health/（未修的按原样带过去），
    # 这样总库把 lib/ 换成 fixed_health/ 前缀后，仓内分页文件仍然齐全
    import shutil
    touched = {os.path.dirname(r) for r in fixes}
    for d in touched:
        src_dir = os.path.join(ROOT, d)
        dst_dir = os.path.join(ROOT, "fixed_health", d)
        os.makedirs(dst_dir, exist_ok=True)
        for f in glob.glob(os.path.join(src_dir, "*.json")):
            dst = os.path.join(dst_dir, os.path.basename(f))
            shutil.copy2(f, dst)          # 无条件覆盖：以本轮 lib 为准
    print(f"整仓带过去 {len(touched)} 个仓 → fixed_health/")

    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    summary = {
        "generated_at": __import__("datetime").datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "configs": len(cfgs),
        "sites": len(status),
        "engines": len(engines),
        "counts": dict(stat),
        "fixed_files": len(out_files),
        "sites_detail": status,
    }
    json.dump(summary, open(os.path.join(ROOT, "dist", "status.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("\n=== 汇总 ===")
    print("配置", len(cfgs), "份 / 站点", len(status), "个")
    for k, v in stat.most_common():
        print(f"  {k:12s} {v}")
    print("修复文件", len(out_files), "份 → fixed_health/")
    # 摘要版：只列异常站点，手机上看不卡
    brief = {"generated_at": summary["generated_at"], "counts": summary["counts"],
             "configs": summary["configs"], "sites": summary["sites"],
             "fixed_files": summary["fixed_files"], "groups": {}}
    for tag in ("no-class", "no-rule", "no-target", "needs-ext", "unknown"):
        g = {}
        for k, v in status.items():
            if tag in v["status"]:
                g.setdefault(v["api"] or "(空)", []).append(
                    {"cfg": v["cfg"], "name": v["name"],
                     **({"fix": v["fix"]} if v.get("fix") else {}),
                     **({"why": v.get("why") or v.get("why2") or v.get("why3")}
                        if (v.get("why") or v.get("why2") or v.get("why3")) else {})})
        brief["groups"][tag] = {
            "total": sum(len(x) for x in g.values()),
            "by_api": {a: len(x) for a, x in sorted(g.items(), key=lambda t: -len(t[1]))[:15]},
            "sample": [x for a, x in sorted(g.items(), key=lambda t: -len(t[1]))[:3] for x in x[:5]],
        }
    json.dump(brief, open(os.path.join(ROOT, "dist", "status_summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("status.json →", os.path.relpath(os.path.join(ROOT, "dist", "status.json"), ROOT),
          "/ 摘要 status_summary.json")


if __name__ == "__main__":
    main()
