# -*- coding: utf-8 -*-
"""probe_dur.py —— 全库采集站：首条片 m3u8 总时长（秒）。<600s 即引流提示片，非真片"""
import json, os, glob, re, urllib.request, urllib.parse, concurrent.futures as cf
from collections import Counter
ROOT=os.path.dirname(os.path.abspath(__file__)); DIST=os.path.join(ROOT,"dist")
UA={"User-Agent":"Mozilla/5.0 (Linux; Android 10) Chrome/100 Mobile"}
def safe(u): return urllib.parse.quote(u,safe=":/?#[]@!$&'()*+,;=%")
def get(u,t=9): return urllib.request.urlopen(urllib.request.Request(safe(u),headers=UA),timeout=t)
def jload(t):
    i=t.find("{"); 
    if i<0: return {}
    try: return json.JSONDecoder().raw_decode(t[i:])[0]
    except Exception: return {}
def one(s):
    r={"name":s.get("name"),"api":s["api"],"sec":0,"v":"?"}
    api=s["api"].strip(); sep="&" if "?" in api else "?"
    for code in ("movie","1"):
        try:
            t=get(api+sep+"ac=videolist&pg=1").read().decode("utf-8","ignore"); j=jload(t)
            lst=j.get("list") or []
            if not lst: continue
            for it in lst[:3]:
                pu=it.get("vod_play_url") or ""
                lines=[g for g in pu.split("$$$") if g.strip()]
                if not lines: continue
                u=lines[0].split("#")[0].split("$")[-1]
                if not u.startswith("http"): continue
                m=get(u).read(400000).decode("utf-8","ignore")
                if "#EXTM3U" not in m: continue
                d=sum(float(x) for x in re.findall(r"#EXTINF:\s*([\d.]+)",m))
                r["sec"]=int(d); r["v"]="短引流(<600s)" if d<600 else "正常片(>=600s)"
                return r
        except Exception as e: e_name=type(e).__name__
    if r["v"]=="?": r["v"]="测不到"
    return r
def main():
    ss,seen=[],set()
    for f in glob.glob(os.path.join(DIST,"collect3","*.json")):
        for s in json.load(open(f,encoding="utf-8")).get("sites",[]):
            if s["api"] not in seen: seen.add(s["api"]); ss.append(s)
    print("全库采集站", len(ss))
    res=[]
    with cf.ThreadPoolExecutor(max_workers=24) as ex:
        for r in ex.map(one, ss): res.append(r)
    c=Counter(r["v"] for r in res); print(dict(c))
    json.dump({"total":len(res),"stat":dict(c),"rows":res},
        open(os.path.join(DIST,"dur_probe.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    short=[r for r in res if r["v"]=="短引流(<600s)"]
    short.sort(key=lambda x:x["sec"])
    print("\n短引流站 %d 个（点了只会看到提示片）:"%len(short))
    for r in short: print(f"   {r['sec']:>4}s  {r['name'][:20]}")
    norm=[r for r in res if r["v"]=="正常片(>=600s)"]
    print("\n正常片 %d 个，示例时长:"%len(norm))
    for r in norm[:8]: print(f"   {r['sec']:>5}s  {r['name'][:20]}")
    md=["# 播放时长体检（判引流片用）","",f"全库采集站 {len(res)} 个，测首条片 m3u8 总时长。","",
        "判据：**真片总时长都在 50 分钟以上**；只有 2~5 分钟、画面里挂着「请使用 XX 专用播放器」的，是源端故意只返回的引流提示片，换内核/换播放器都救不了——它给的就只有这一段。","",
        f"## 短引流站（{len(short)} 个，偏差体验来源）","","| 时长 | 站名 |","|---|---|"]
    for r in short: md.append(f"| {r['sec']}s | {str(r['name']).replace('|','\\|')} |")
    open(os.path.join(DIST,"short_dur.md"),"w",encoding="utf-8").write("\n".join(md))
if __name__=="__main__": main()
