# -*- coding: utf-8 -*-
"""probe_disguise.py —— 判断各站分片是不是「假扩展名 + 真TS」
ffd8 开头且内部含 188 字节 TS 包 → IJK/MPV 能播，EXO 播不了
"""
import json, os, re, urllib.request, urllib.parse, concurrent.futures as cf
from collections import Counter

ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 10) Chrome/100 Mobile"}
def safe(u): return urllib.parse.quote(u, safe=":/?#[]@!$&'()*+,;=%")
def get(u, t=12): return urllib.request.urlopen(urllib.request.Request(safe(u), headers=UA), timeout=t)

def ts_start(d):
    """返回 TS 起点下标（连续 188 包），没有返回 -1"""
    for p in [i for i in range(min(len(d), 3000)) if d[i] == 0x47][:600]:
        n = 0; i = p
        while i < len(d) and d[i] == 0x47 and (i - p) % 188 == 0 and n < 12:
            n += 1; i += 188
        if n >= 8: return p
    return -1

def one(s):
    r = {"name": s.get("name"), "api": s["api"], "status": "?"}
    u = s.get("url") or ""
    if not u: return r
    try:
        b = get(u).read(4000)
        if b"#EXTM3U" not in b: r["status"] = "非m3u8"; return r
        txt = b.decode("utf-8", "ignore")
        segs = [l.strip() for l in txt.splitlines() if l.strip() and not l.startswith("#")]
        if not segs: r["status"] = "无分片"; return r
        base = u.rsplit("/", 1)[0] + "/"
        seg = segs[0] if segs[0].startswith("http") else base + segs[0]
        if seg.endswith(".m3u8"):
            b2 = get(seg).read(4000); t2 = b2.decode("utf-8", "ignore")
            s2 = [l.strip() for l in t2.splitlines() if l.strip() and not l.startswith("#")]
            if not s2: r["status"] = "子m3u8空"; return r
            seg = s2[0] if s2[0].startswith("http") else seg.rsplit("/", 1)[0] + "/" + s2[0]
        head = get(seg).read(2048)
        p = ts_start(head)
        if head[:2] == b"\xff\xd8" and p > 0:
            r["status"] = "假JPEG+真TS"; r["skip"] = p
        elif head[:2] == b"\xff\xd8":
            r["status"] = "真图片(提示页)"
        elif head[0:1] == b"\x47":
            r["status"] = "正常TS"
        elif b"#EXTM3U" in head:
            r["status"] = "子m3u8"
        else:
            r["status"] = "其他:" + head[:4].hex()
    except Exception as e:
        r["status"] = "err:" + (str(getattr(e, "code", "")) or type(e).__name__)
    return r

def main():
    pp = json.load(open(os.path.join(DIST, "play_probe.json"), encoding="utf-8"))
    rows = [r for r in pp["rows"] if r.get("url") and r["status"].split(":")[0] in ("m3u8+segFail", "image(提示页)", "m3u8+seg")]
    print("检测", len(rows))
    res = []
    with cf.ThreadPoolExecutor(max_workers=20) as ex:
        for r in ex.map(one, rows): res.append(r)
    c = Counter(r["status"] for r in res)
    print(dict(c))
    json.dump({"total": len(res), "stat": dict(c), "rows": res},
              open(os.path.join(DIST, "disguise_probe.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    d = [r for r in res if r["status"] == "假JPEG+真TS"]
    print("\n假JPEG+真TS（IJK/MPV 可播）", len(d), "个，例：")
    for r in d[:10]: print("  ", r["name"], "跳过", r.get("skip"), "字节")

if __name__ == "__main__":
    main()
