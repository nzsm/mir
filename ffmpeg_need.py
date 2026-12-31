# -*- coding: utf-8 -*-
"""ffmpeg_need.py —— 列出「分片是假扩展名/伪头，必须用 ffmpeg 内核」的站
并把它们从误删里放回可用入口（good_uid_index3）
"""
import json, os, glob, re
ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"

dg = json.load(open(os.path.join(DIST, "disguise_probe.json"), encoding="utf-8"))
need = {r["api"]: r["status"] for r in dg["rows"] if r["status"] in ("假JPEG+真TS", "正常TS")}
print("需 ffmpeg 内核（或本就正常）的站:", len(need))

# 真正的坏站：明确是图片、或地址死
pp = json.load(open(os.path.join(DIST, "play_probe.json"), encoding="utf-8"))
bad = set()
for r in pp["rows"]:
    if r["status"] == "dead":
        bad.add(r["api"])
    elif r["status"] == "image(提示页)" and r["api"] not in need:
        bad.add(r["api"])
print("仍判定播不了的:", len(bad))

idx = json.load(open(os.path.join(DIST, "good_uid_index.json"), encoding="utf-8"))
out_dir = os.path.join(DIST, "good_uid_lib3"); os.makedirs(out_dir, exist_ok=True)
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
                 "url": "%s/dist/good_uid_lib3/%s" % (BASE, fn)})
json.dump({"urls": urls}, open(os.path.join(DIST, "good_uid_index3.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("good_uid_index3:", len(urls), "仓 | 剔除", dropped, "站")

lines = ["# 需要 ffmpeg 内核（IJK / MPV）才能播的站", "",
         "这些站的分片把视频伪装成了图片扩展名（.jpeg/.png），文件里其实是完整视频：",
         "EXO 内核按扩展名当图片处理，画面会停住、码率显示 0；IJK 或 MPV 用的是 ffmpeg，能直接认出来。", "",
         "| 站名 | 伪装方式 |", "|---|---|"]
for r in dg["rows"]:
    if r["status"] == "假JPEG+真TS":
        lines.append("| %s | 前 %s 字节假 JPEG 头 + 真 TS 视频 |" % (r["name"], r.get("skip")))
    elif r["status"] == "正常TS":
        lines.append("| %s | 扩展名是图片，内容是纯 TS 视频 |" % r["name"])
open(os.path.join(DIST, "needs_ffmpeg.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("清单 → dist/needs_ffmpeg.md")
