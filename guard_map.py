#!/usr/bin/env python3
# 把“加固壳里的 Guard 类”对应回具体站点：类名 / 站点中文名 / 域名 / 站数 / 所在仓。
# 只读 fixed/ 配置，不碰 jar，不改任何东西。
import json, os, re, glob, collections
ROOT = os.path.dirname(os.path.abspath(__file__))
URL_RE = re.compile(r"https?://([^/\"'\s,}]+)")

def dom_of(ext):
    if not isinstance(ext, str): return ""
    for m in URL_RE.finditer(ext):
        d = m.group(1).split(":")[0].lower()
        if d and not d.endswith((".png", ".jpg", ".jpeg", ".gif", ".svg")):
            return d
    return ""

def main():
    agg = {}
    for p in glob.glob(os.path.join(ROOT, "fixed/*/**/*.json"), recursive=True):
        try: j = json.load(open(p, encoding="utf-8", errors="ignore"))
        except Exception: continue
        if not isinstance(j, dict): continue
        repo = os.path.relpath(p, os.path.join(ROOT, "fixed")).split(os.sep)[0]
        for s in (j.get("sites") or []):
            if not isinstance(s, dict): continue
            a = s.get("api")
            if not isinstance(a, str) or "Guard" not in a: continue
            cls = a[4:] if a.startswith("csp_") else a.split(".")[-1]
            e = agg.setdefault(cls, {"cls": cls, "api": a, "names": collections.Counter(),
                                     "domains": collections.Counter(), "repos": collections.Counter(), "keys": []})
            e["names"][str(s.get("name") or "未命名")] += 1
            d = dom_of(s.get("ext")) or dom_of(s.get("api"))
            if d: e["domains"][d] += 1
            e["repos"][repo] += 1
            if len(e["keys"]) < 6: e["keys"].append(str(s.get("key") or ""))
    out = []
    for cls, e in agg.items():
        n = sum(e["names"].values())
        out.append({"cls": cls, "api": e["api"], "sites": n,
                    "names": [k for k, _ in e["names"].most_common(6)],
                    "domains": [k for k, _ in e["domains"].most_common(3)],
                    "repos": [k for k, _ in e["repos"].most_common(3)],
                    "keys": e["keys"][:4]})
    out.sort(key=lambda x: -x["sites"])
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    json.dump({"note": "加固壳 Guard 类 → 站点对照；想自己重写的按这张表圈。",
               "classes": len(out), "sites": sum(x["sites"] for x in out), "items": out},
              open(os.path.join(ROOT, "dist/guard_map.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    # 可读清单
    lines = ["# 加固包里的站点清单（按站数排序）", "",
             f"共 {len(out)} 个 Guard 类、{sum(x['sites'] for x in out)} 个站。圈出要的，我按公开接口重写。", "",
             "| # | 类名 | 站点 | 站数 | 域名 | 所在仓 |", "|---|---|---|---|---|---|"]
    for i, x in enumerate(out[:60], 1):
        lines.append(f"| {i} | {x['cls']} | {'、'.join(x['names'][:3])} | {x['sites']} | "
                     f"{'、'.join(x['domains'][:2]) or '-'} | {x['repos'][0] if x['repos'] else '-'} |")
    open(os.path.join(ROOT, "加固站点清单.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("Guard 类:", len(out), " 站:", sum(x["sites"] for x in out))
    for x in out[:12]:
        print(f"  {x['cls']:22} {x['sites']:4}站  {'、'.join(x['names'][:2])}  {'、'.join(x['domains'][:1])}")

if __name__ == "__main__":
    main()
