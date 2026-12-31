# -*- coding: utf-8 -*-
"""probe_dur3.py —— 修正子列表拼接（/ 开头按域名根），拿 0s 站的真实时长"""
import json, os, glob, re, urllib.request, urllib.parse, concurrent.futures as cf
from collections import Counter
ROOT=os.path.dirname(os.path.abspath(__file__)); DIST=os.path.join(ROOT,"dist")
UA={"User-Agent":"Mozilla/5.0 (Linux; Android 10) Chrome/100"}
def safe(u): return urllib.parse.quote(u,safe=":/?#[]@!$&'()*+,;=%")
def get(u,t=9): return urllib.request.urlopen(urllib.request.Request(safe(u),headers=UA),timeout=t)
def jload(t):
    i=t.find("{")
    if i<0: return {}
    try: return json.JSONDecoder().raw_decode(t[i:])[0]
    except Exception: return {}
def join(base, s):
    if s.startswith("http"): return s
    p=urllib.parse.urlsplit(base); host=f"{p.scheme}://{p.netloc}"
    if s.startswith("/"): return host+s
    return base.rsplit("/",1)[0]+"/"+s
def dur_of(u, depth=0):
    m=get(u).read(600000).decode("utf-8","ignore")
    if "#EXTM3U" not in m: return None, "非m3u8"
    durs=[float(x) for x in re.findall(r"#EXTINF:\s*([\d.]+)",m)]
    if durs: return int(sum(durs)), "ok"
    if depth>=2: return None, "无EXTINF"
    segs=[l.strip() for l in m.splitlines() if l.strip() and not l.startswith("#")]
    subs=[s for s in segs if ".m3u8" in s.lower()] or segs[:1]
    for s in subs[:2]:
        try:
            d,st=dur_of(join(u,s), depth+1)
            if d: return d,"ok"
        except Exception: pass
    return None,"子列表空"
def one(s):
    r={"name":s.get("name"),"api":s["api"],"sec":0,"v":"?","err":""}
    api=s["api"].strip(); sep="&" if "?" in api else "?"
    try:
        j=jload(get(api+sep+"ac=videolist&pg=1").read().decode("utf-8","ignore"))
        for it in (j.get("list") or [])[:3]:
            pu=it.get("vod_play_url") or ""
            for g in [x for x in pu.split("$$$") if x.strip()]:
                u=g.split("#")[0].split("$")[-1]
                if not u.startswith("http"): continue
                try:
                    d,st=dur_of(u)
                    if d:
                        r["sec"]=d; r["v"]="短引流(<600s)" if d<600 else "正常片(>=600s)"
                        return r
                    r["err"]=st
                except Exception as e: r["err"]=type(e).__name__
    except Exception as e: r["err"]="api:"+type(e).__name__
    r["v"]="测不到"; return r
def main():
    old=json.load(open(os.path.join(DIST,"dur_probe2.json"),encoding="utf-8"))
    need={x["api"] for x in old["rows"] if x["sec"]==0}
    ss,seen=[],set()
    for f in glob.glob(os.path.join(DIST,"collect3","*.json")):
        for s in json.load(open(f,encoding="utf-8")).get("sites",[]):
            if s["api"] in need and s["api"] not in seen: seen.add(s["api"]); ss.append(s)
    print("重测", len(ss))
    new={}
    with cf.ThreadPoolExecutor(max_workers=22) as ex:
        for r in ex.map(one, ss):
            if r["sec"]: new[r["api"]]=r
    print("拿到时长", len(new))
    rows=[new.get(r["api"], r) for r in old["rows"]]
    c=Counter(r["v"] for r in rows); print(dict(c))
    json.dump({"total":len(rows),"stat":dict(c),"rows":rows},
        open(os.path.join(DIST,"dur_probe3.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    short=sorted([r for r in rows if r["v"]=="短引流(<600s)"], key=lambda x:x["sec"])
    print("\n=== 短引流 %d 个 ==="%len(short))
    for r in short: print(f"  {r['sec']:>4}s  {r['name'][:24]}")
    norm=sorted([r for r in rows if r["v"]=="正常片(>=600s)"], key=lambda x:x["sec"])
    print("\n=== 正常片 %d 个，最短 5 个 ==="%len(norm))
    for r in norm[:5]: print(f"  {r['sec']:>5}s  {r['name'][:24]}")
if __name__=="__main__": main()
