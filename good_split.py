# -*- coding: utf-8 -*-
"""good_split.py —— 只留实测能出首页的站，重出一份"能开优先"入口
数据源：class_lib3（csp）+ collect3（采集）
判据：csp_rule_probe3.json 里 status=ok/not-json；content_probe.json 里采集 status=ok
站名、api、spider 全部原样，只做筛选不删站（全量入口 all_index3 仍在）
"""
import json, os, glob

ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"

try:
    ok_csp = {(r["key"], r["api"]) for r in json.load(open(os.path.join(DIST, "csp_rule_probe3.json"), encoding="utf-8"))["rows"]
              if r["status"] in ("ok", "not-json")}
except Exception:
    raise SystemExit("缺 csp_rule_probe3.json，先跑 probe_csp.py")
try:
    ok_col = {(r["key"], r["api"]) for r in json.load(open(os.path.join(DIST, "content_probe.json"), encoding="utf-8"))["rows"]
              if r["kind"] == "http" and r["status"] == "ok"}
except Exception:
    ok_col = set()   # 没跑采集实测就只筛 csp

# 用原中文仓名，不出现哈希
NAME = {}
for src in ("class_index3.json", "collect_ok3.json"):
    d = json.load(open(os.path.join(DIST, src), encoding="utf-8"))
    for u in d.get("urls", []):
        NAME[os.path.basename(u["url"]).replace(".json", "")] = u["name"]

out_dir = os.path.join(DIST, "good_lib"); os.makedirs(out_dir, exist_ok=True)
rows, total = [], 0
for f in sorted(glob.glob(os.path.join(DIST, "class_lib3", "*.json"))):
    d = json.load(open(f, encoding="utf-8"))
    keep = [s for s in d.get("sites", []) if (s.get("key"), s.get("api")) in ok_csp]
    if not keep: continue
    nm = os.path.basename(f)
    conf = {"spider": d.get("spider", ""), "sites": keep}
    json.dump(conf, open(os.path.join(out_dir, nm), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    rows.append((NAME.get(nm.replace(".json", ""), nm.replace(".json", "")), nm, len(keep))); total += len(keep)

for f in sorted(glob.glob(os.path.join(DIST, "collect3", "*.json"))):
    d = json.load(open(f, encoding="utf-8"))
    keep = [s for s in d.get("sites", []) if (s.get("key"), s.get("api")) in ok_col]
    if not keep: continue
    nm = "c_" + os.path.basename(f)
    json.dump({"spider": d.get("spider", ""), "sites": keep},
              open(os.path.join(out_dir, nm), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    rows.append((NAME.get(os.path.basename(f).replace(".json", ""), nm), nm, len(keep))); total += len(keep)

rows.sort(key=lambda x: -x[2])
import re as _re
def pretty(n):
    n = _re.sub(r"类仓(\d*)·", "", n)
    n = _re.sub(r"（\d+站）", "", n).strip()
    return n
json.dump({"urls": [{"name": "能开%02d·%s（%d站）" % (i, pretty(r[0]), r[2]),
                     "url": "%s/dist/good_lib/%s" % (BASE, r[1])} for i, r in enumerate(rows, 1)]},
          open(os.path.join(DIST, "good_index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("能开仓", len(rows), "| 能开站", total)
for r in rows[:10]: print("  ", r[0], r[2])
