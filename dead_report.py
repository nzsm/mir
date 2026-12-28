#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dead_report.py —— 把"被剔掉的死站"按域名分组列成中文清单
产出：
  dist/dead.json   结构化（域名 → 站数 → 站名/所在仓）
  dist/dead.md     手机能直接看的中文表格
"""
import glob
import json
import os
import urllib.parse

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "dist")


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


def main():
    dns = json.load(open(os.path.join(OUT, "domain_dns.json"), encoding="utf-8"))
    fail = set(dns["dns_fail"])
    groups = {}
    py = []
    for f in glob.glob(os.path.join(ROOT, "lib", "*", "*.json")):
        repo = os.path.dirname(f).split(os.sep)[-1].split("__")[-1]
        try:
            cfg = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for st in cfg.get("sites", []):
            ext = st.get("ext")
            name = str(st.get("name") or "")
            if isinstance(ext, str) and (ext.strip().lower().endswith(".py") or "/py/" in ext):
                py.append({"name": name, "repo": repo})
                continue
            h = host_of(st)
            if h and h in fail:
                g = groups.setdefault(h, {"host": h, "count": 0, "sites": []})
                g["count"] += 1
                if len(g["sites"]) < 10:
                    g["sites"].append({"name": name, "repo": repo})

    rows = sorted(groups.values(), key=lambda x: -x["count"])
    total = sum(r["count"] for r in rows)
    json.dump({"dead_total": total, "domains": len(rows), "py": len(py), "groups": rows},
              open(os.path.join(OUT, "dead.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    lines = [f"# 被剔掉的死站清单", "",
             f"- 域名已注销（DNS 查不到）：**{len(rows)}** 个域名，**{total}** 个站",
             f"- PY 脚本站（仓里没有 python 运行时）：**{len(py)}** 个站", "",
             "## 死域名明细（按影响站数排序）", "",
             "| 域名 | 剔掉站数 | 都是谁 |", "|---|---|---|"]
    for r in rows[:200]:
        names = "、".join(str(s["name"])[:18] or "（无名）" for s in r["sites"][:3])
        if r["count"] > 3:
            names += " …"
        lines.append(f"| {r['host']} | {r['count']} | {names} |")
    lines += ["", "## PY 脚本站（要跑得先换带 python 的引擎包）", "",
              "、".join(str(p["name"])[:16] or "（无名）" for p in py[:60])]
    open(os.path.join(OUT, "dead.md"), "w", encoding="utf-8").write("\n".join(lines))
    print(f"死域名 {len(rows)} 个 / 死站 {total} 个 / PY {len(py)} 个")
    print("写出 dist/dead.json、dist/dead.md")


if __name__ == "__main__":
    main()
