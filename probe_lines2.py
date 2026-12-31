# -*- coding: utf-8 -*-
"""probe_lines2.py —— 干净版：每站取首条片首条线路，看总时长 + 首段是图还是视频"""
import json, os, glob, re, urllib.request, urllib.parse, concurrent.futures as cf
from collections import Counter
ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 10) Chrome/100 Mobile"}
def safe(u): return urllib.parse.quote(u, safe=":/?#[]@!$&'()*+,;=%")
def get(u, t=12): return urllib.request.urlopen(urllib.request.Request(safe(u), headers=UA), timeout=t)

def kind_of(url):
    try: b = get(url, 10).read(3000)
    except Exception: return "取不到"
    if b[:2] == b"\xff\xd8":
        for p in [i for i in range(min(len(b), 2500)) if b[i] == 0x47][:300]:
            n = 0; i = p
            while i < len(b) and b[i] == 0x47 and (i-p) % 188 == 0 and n < 5:
                n += 1; i += 188
            if n >= 4: return "假图头真视频"
        return "图片"
    if b[:1] == b"\x47": return "视频"
    return "未知" + b[:2].hex()

def one(s):
    r = {"name": s.get("name"), "api": s["api"], "verdict": "?", "sec": 0, "kind": "", "nline": 0}
    api = s["api"].strip(); sep = "&" if "?" in api else "?"
    try:
        t = get(api + sep + "ac=class").read().decode("utf-8", "ignore")
        j = json.loads(t[t.find("{"):]) if "{" in t else {}
        cl = j.get("class") or []
        tid = cl[0].get("type_id", "") if cl else ""
        t2 = get(api + sep + "ac=videolist&t=%s&pg=1" % str(tid)).read().decode("utf-8", "ignore")
        j2 = json.loads(t2[t2.find("{"):]) if "{" in t2 else {}
        lst = j2.get("list") or []
        if not lst:
            r["verdict"] = "无片"; return r
        pu = lst[0].get("vod_play_url") or ""
        lines = [g for g in pu.split("$$$") if g.strip()]
        r["nline"] = len(lines)
        if not lines:
            r["verdict"] = "无播放地址"; return r
        u = lines[0].split("#")[0].split("$")[-1]
        if not u.startswith("http"):
            r["verdict"] = "地址异常"; return r
        m = get(u).read(300000).decode("utf-8", "ignore")
        if "#EXTM3U" not in m:
            r["verdict"] = "非m3u8"; return r
        durs = [float(x) for x in re.findall(r"#EXTINF:\s*([\d.]+)", m)]
        r["sec"] = int(sum(durs))
        segs = [l.strip() for l in m.splitlines() if l.strip() and not l.startswith("#")]
        if not segs:
            r["verdict"] = "空列表"; return r
        base = u.rsplit("/", 1)[0] + "/"
        s1 = segs[0] if segs[0].startswith("http") else base + segs[0]
        if s1.lower().endswith(".m3u8") or ".m3u8" in s1.lower():
            m2 = get(s1).read(300000).decode("utf-8", "ignore")
            segs2 = [l.strip() for l in m2.splitlines() if l.strip() and not l.startswith("#")]
            if segs2:
                s1 = segs2[0] if segs2[0].startswith("http") else s1.rsplit("/", 1)[0] + "/" + segs2[0]
        r["kind"] = kind_of(s1)
        if r["kind"] == "图片": r["verdict"] = "整段图片(引流)" if r["sec"] and r["sec"] < 600 else "图片分片"
        elif r["kind"] == "假图头真视频": r["verdict"] = "假图头真视频(需IJK/MPV)"
        elif r["kind"] == "视频": r["verdict"] = "视频正常"
        elif r["kind"] == "取不到": r["verdict"] = "分片取不到"
        else: r["verdict"] = "未知"
    except Exception as e:
        r["verdict"] = "err:" + type(e).__name__
    return r

def main():
    ok = set()
    for x in json.load(open(os.path.join(DIST, "content_probe.json"), encoding="utf-8"))["rows"]:
        if x["kind"] == "http" and x["status"] == "ok": ok.add(x["api"])
    ss, seen = [], set()
    for f in glob.glob(os.path.join(DIST, "collect3", "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        for s in d.get("sites", []):
            if s["api"] in ok and s["api"] not in seen:
                seen.add(s["api"]); ss.append(s)
    print("待测", len(ss))
    res = []
    with cf.ThreadPoolExecutor(max_workers=20) as ex:
        for r in ex.map(one, ss): res.append(r)
    c = Counter(r["verdict"] for r in res)
    print(dict(c))
    json.dump({"total": len(res), "stat": dict(c), "rows": res},
              open(os.path.join(DIST, "line_probe.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for v in ("整段图片(引流)", "假图头真视频(需IJK/MPV)", "视频正常"):
        n = [r for r in res if r["verdict"] == v]
        if n:
            print(f"\n{v} —— {len(n)} 个")
            for r in n[:5]: print(f"   {r['name'][:14]:16} 时长{r['sec']}s 线路{r['nline']}")

if __name__ == "__main__":
    main()
