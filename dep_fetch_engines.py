#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dep_fetch_engines.py —— 按新规则补抓"被引用但镜像缺失"的引擎类文件
只处理 .png/.jpg/.jpeg/.aowu/.gz/.bin/.jar/.so 这类，文本规则(.js/.json)不在这里动。
抓回后按文件头判定：zip(jar) 或纯文本才落地，真图片丢弃。
"""
import concurrent.futures as cf, json, os, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
MIRROR = os.path.join(ROOT, "mirror")
UA = {"User-Agent": "Mozilla/5.0"}
EXT = (".png", ".jpg", ".jpeg", ".aowu", ".gz", ".bin", ".jar", ".so", ".dat")


def one(x):
    url = "https://raw.githubusercontent.com/%s/%s/%s" % (x["repo"], x["branch"], x["tgt"])
    dst = os.path.join(MIRROR, x["repo"].replace("/", "__"), x["tgt"])
    if os.path.exists(dst):
        return "skip"
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            buf = r.read(12 * 1024 * 1024)
    except Exception:
        return "fail"
    if len(buf) < 8:
        return "fail"
    iszip = buf[:4] == b"PK\x03\x04"
    head = buf[:4096]
    texty = sum(1 for b in head if b in (9, 10, 13) or 32 <= b <= 126 or b >= 0xC0) / len(head) > 0.9
    if not iszip and not texty:
        return "notengine"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, "wb").write(buf)
    return "ok:%d:%s" % (len(buf), "zip" if iszip else "text")


def main():
    m = json.load(open(os.path.join(ROOT, "dist", "dep_missing.json"), encoding="utf-8"))
    todo = [x for x in m if x["head"].lower().endswith(EXT)]
    seen = set()
    uniq = []
    for x in todo:
        k = (x["repo"], x["branch"], x["tgt"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(x)
    print("待补引擎", len(uniq))
    res = {"ok": 0, "fail": 0, "skip": 0, "notengine": 0}
    with cf.ThreadPoolExecutor(max_workers=10) as ex:
        for r in ex.map(one, uniq):
            key = r.split(":")[0]
            res[key] = res.get(key, 0) + 1
            if key == "ok":
                print("  ✓", r)
    print("结果", res)


if __name__ == "__main__":
    main()
