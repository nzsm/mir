# -*- coding: utf-8 -*-
"""pic_clean.py —— 把图片全挂的站从"能开优先"入口剔除，另出中文清单"""
import json, os, glob

ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"

ph = json.load(open(os.path.join(DIST, "pic_health.json"), encoding="utf-8"))
bad = {(r["key"]) for r in ph["rows"] if r["status"] == "pic-dead"} if all("key" in r for r in ph["rows"]) else set()
bad_api = {r["api"] for r in ph["rows"] if r["status"] == "pic-dead"}
part_api = {r["api"] for r in ph["rows"] if r["status"] == "partial"}

out_dir = os.path.join(DIST, "good_lib2"); os.makedirs(out_dir, exist_ok=True)
idx = json.load(open(os.path.join(DIST, "good_index.json"), encoding="utf-8"))
urls, dropped = [], 0
for u in idx["urls"]:
    fn = os.path.basename(u["url"])
    src = os.path.join(DIST, "good_lib", fn)
    d = json.load(open(src, encoding="utf-8"))
    keep = [s for s in d.get("sites", []) if s.get("api") not in bad_api]
    dropped += len(d.get("sites", [])) - len(keep)
    if not keep: continue
    json.dump({"spider": d.get("spider", ""), "sites": keep},
              open(os.path.join(out_dir, fn), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    nm = u["name"]
    import re
    inner = re.sub(r"（\d+站）$", "（%d站）" % len(keep), nm)
    urls.append({"name": inner, "url": "%s/dist/good_lib2/%s" % (BASE, fn)})

json.dump({"urls": urls}, open(os.path.join(DIST, "good_index2.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("仓", len(urls), "| 剔除图片全挂站", dropped, "个")

# 中文清单
lines = ["# 缩略图不显示的站（图片域名本身已挂，不是播放器问题）", "",
         "实测方式：取该站首条片的 vod_pic，直连请求看是否返回图片。", ""]
lines.append("| 站名 | 图片地址 | 状态 |")
lines.append("|---|---|---|")
for r in ph["rows"]:
    if r["status"] in ("pic-dead", "partial"):
        tag = "图片全挂" if r["status"] == "pic-dead" else "部分挂"
        lines.append("| %s | `%s` | %s |" % (r["name"], (r["pic"] or "")[:70], tag))
open(os.path.join(DIST, "pic_bad.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("清单", len([r for r in ph["rows"] if r["status"] in ("pic-dead", "partial")]), "条 → dist/pic_bad.md")
