# -*- coding: utf-8 -*-
"""probe_home.py —— 首页体检：找出「切换主页没分类」和「分类里没内容」的站
静态层：解析 ext 形态 + 规则里的 class/分类定义；不做重请求。
输出 dist/home_probe.json
"""
import json, os, glob, re, urllib.parse

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, "dist")
MIR  = os.path.join(ROOT, "mirror")

def all_sites():
    """从所有对外入口仓聚合站点，按 key+api 去重"""
    seen, out = set(), []
    files = sorted(glob.glob(os.path.join(DIST, "class_lib", "*.json"))) \
          + sorted(glob.glob(os.path.join(DIST, "js_all", "*.json"))) \
          + sorted(glob.glob(os.path.join(DIST, "py_all", "*.json"))) \
          + sorted(glob.glob(os.path.join(DIST, "collect", "*.json")))
    for f in files:
        try: d = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        for s in d.get("sites", []):
            k = (s.get("key"), s.get("api"))
            if k in seen: continue
            seen.add(k); s["_g"] = os.path.basename(f); out.append(s)
    return out

def shape(e):
    if isinstance(e, dict): return "dict"
    if not e: return "empty"
    if not isinstance(e, str): return "other"
    t = e.strip()
    if t.startswith("$$$"): return "dollar"
    if t.startswith("http"): return "url"
    if t.startswith("./") or t.startswith("assets://") or t.startswith("file://"): return "rel"
    if t.startswith("{"): return "json"
    return "opaque"

def pick_json(e):
    """从各种形态里尽力取出规则 JSON 文本"""
    t = e.strip() if isinstance(e, str) else ""
    if not t: return None
    if t.startswith("$$$"):
        p = t.split("$$$")
        t = p[1] if len(p) > 1 else ""
        return ("url", t) if t.startswith("http") else ("raw", t)
    if t.startswith("http"): return ("url", t)
    if t.startswith("./") or t.startswith("assets://"):
        return ("rel", t)
    if t.startswith("{"): return ("raw", t)
    return ("opaque", t)

def find_class(rule):
    """规则里是否有分类定义"""
    if not isinstance(rule, dict): return None
    for k in ("class", "classes", "categories", "category"):
        v = rule.get(k)
        if v:
            if isinstance(v, list) and len(v): return k
            if isinstance(v, str) and v.strip(): return k
    # XBPQ 风格：sites 里带 ext 或 url 也可能算
    return None

IDX = None
def build_idx():
    """一次性建 mirror 文件名索引，避免每站递归扫盘"""
    global IDX
    if IDX is not None: return IDX
    IDX = {}
    for root, dirs, files in os.walk(MIR):
        for fn in files:
            IDX.setdefault(fn, []).append(os.path.join(root, fn))
    return IDX

def local_path(rel):
    p = rel.split("?")[0].split("#")[0]
    p = p.replace("assets://", "").lstrip("./")
    for c in (os.path.join(MIR, p), os.path.join(ROOT, p)):
        if os.path.isfile(c): return c
    hits = build_idx().get(os.path.basename(p))
    return hits[0] if hits else None

def main():
    build_idx()
    sites = all_sites()
    stat, rows = {}, []
    for s in sites:
        api = str(s.get("api") or "")
        e   = s.get("ext")
        r = {"key": s.get("key"), "name": s.get("name"), "api": api,
             "group": s.get("_g"), "sh": shape(e)}
        kind = ""
        if api.startswith("csp_"):
            kind = "csp"
        elif api.endswith(".py") or ".py?" in api:
            kind = "py"
        elif api.endswith(".js") or ".js?" in api or api.startswith("js_"):
            kind = "js"
        elif api.startswith("http"):
            kind = "http"
        else:
            kind = "other"
        r["kind"] = kind
        stat[(kind, r["sh"])] = stat.get((kind, r["sh"]), 0) + 1
        # 只对 csp 站深挖分类定义
        if kind == "csp":
            p = pick_json(e) if e else None
            if p is None:
                r["home"] = "no-ext"
            elif p[0] == "opaque":
                r["home"] = "enc-ext"          # 加密 ext，静态看不出来
            elif p[0] == "rel":
                lp = local_path(p[1])
                if not lp:
                    r["home"] = "ext-missing"   # 相对路径且本地没这个文件 → 首页必空
                else:
                    try:
                        txt = open(lp, encoding="utf-8", errors="ignore").read().strip()
                        rule = json.loads(txt)
                        r["home"] = "ok" if find_class(rule) else "no-class"
                    except Exception:
                        r["home"] = "ext-bad"
            elif p[0] == "url":
                r["home"] = "ext-url"           # 远程规则，需实测
            else:
                try:
                    rule = json.loads(p[1])
                    r["home"] = "ok" if find_class(rule) else "no-class"
                except Exception:
                    r["home"] = "ext-bad"
        rows.append(r)

    out = {"total": len(sites), "by_shape": {f"{k[0]}|{k[1]}": v for k, v in sorted(stat.items(), key=lambda x: -x[1])}, "rows": rows}
    json.dump(out, open(os.path.join(DIST, "home_probe.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("站点总数", len(sites))
    print("\n按类型×ext形态：")
    for k, v in sorted(stat.items(), key=lambda x: -x[1])[:18]:
        print(f"  {k[0]:6} {k[1]:10} {v}")
    from collections import Counter
    c = Counter(r.get("home") for r in rows if r.get("kind") == "csp")
    print("\ncsp 站首页判定：")
    for k, v in c.most_common(): print(f"  {k:14} {v}")

if __name__ == "__main__":
    main()
