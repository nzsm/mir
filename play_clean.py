# -*- coding: utf-8 -*-
"""play_clean.py —— 把播放链路明确不通的站从可用入口剔除（不删全量站）"""
import json, os, glob, re
ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"
pp = json.load(open(os.path.join(DIST, "play_probe.json"), encoding="utf-8"))
bad = {r["api"] for r in pp["rows"] if r["status"] == "image(提示页)" or r["status"] == "dead"}
print("剔除：播放返回提示页/地址已死", len(bad), "个 api")

idx = json.load(open(os.path.join(DIST, "good_uid_index.json"), encoding="utf-8"))
out_dir = os.path.join(DIST, "good_uid_lib2"); os.makedirs(out_dir, exist_ok=True)
urls, dropped = [], 0
for u in idx["urls"]:
    p = os.path.join(DIST, u["url"].split("/dist/", 1)[-1])
    d = json.load(open(p, encoding="utf-8"))
    keep = [s for s in d["sites"] if s.get("api") not in bad]
    dropped += len(d["sites"]) - len(keep)
    if not keep: continue
    fn = os.path.basename(p)
    json.dump({"spider": d.get("spider", ""), "sites": keep},
              open(os.path.join(out_dir, fn), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    urls.append({"name": re.sub(r"（\d+站）$", "（%d站）" % len(keep), u["name"]),
                 "url": "%s/dist/good_uid_lib2/%s" % (BASE, fn)})
json.dump({"urls": urls}, open(os.path.join(DIST, "good_uid_index2.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("仓", len(urls), "| 剔除站", dropped)

# 中文清单
lines = ["# 点开会出「提示页 / 播不了」的站（源端自己挡的，不是播放器问题）", "",
         "实测方式：取首条片的播放地址直连，看返回的是视频分片还是图片/404。", "",
         "| 站名 | 接口 | 症状 |", "|---|---|---|"]
for r in pp["rows"]:
    if r["status"] in ("image(提示页)", "dead", "m3u8+segFail"):
        tag = {"image(提示页)": "播放地址返回图片（防盗提示页）",
               "dead": "播放地址已死",
               "m3u8+segFail": "m3u8 能读但分片取不到"}[r["status"]]
        lines.append("| %s | `%s` | %s |" % (r["name"], r["api"][:70], tag))
open(os.path.join(DIST, "play_bad.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("清单 → dist/play_bad.md")
