# -*- coding: utf-8 -*-
"""probe_dur2.py —— 补测：展开主列表/子列表拿真实时长，合并进 dur_probe.json"""
import json, os, glob, re, urllib.request, urllib.parse, concurrent.futures as cf
from collections import Counter
ROOT=os.path.dirname(os.path.abspath(__file__)); DIST=os.path.join(ROOT,"dist")
UA={"User-Agent":"Mozilla/5.0 (Linux; Android 10) Chrome/100 Mobile"}
def safe(u): return urllib.parse.quote(u,safe=":/?#[]@!$&'()*+,;=%")
def get(u,t=9): return urllib.request.urlopen(urllib.request.Request(safe(u),headers=UA),timeout=t)
def jload(t):
    i=t.find("{")
    if i<0: return {}
    try: return json.JSONDecoder().raw_decode(t[i:])[0]
    except Exception: return {}
def dur_of(u, depth=0):
    m=get(u).read(500000).decode("utf-8","ignore")
    if "#EXTM3U" not in m: return None, "非m3u8"
    durs=[float(x) for x in re.findall(r"#EXTINF:\s*([\d.]+)",m)]
    if durs: return int(sum(durs)), "ok"
    if depth>=2: return None, "无EXTINF"
    segs=[l.strip() for l in m.splitlines() if l.strip() and not l.startswith("#")]
    subs=[s for s in segs if ".m3u8" in s.lower()]
    base=u.rsplit("/",1)[0]+"/"
    for s in subs[:2]:
        s2=s if s.startswith("http") else base+s
        try:
            d,st=dur_of(s2, depth+1)
            if d: return d, "ok"
        except Exception: pass
    return None, "子列表也空"
def one(s):
    r={"name":s.get("name"),"api":s["api"],"sec":0,"v":"?"}
    api=s["api"].strip(); sep="&" if "?" in api else "?"
    err=""
    try:
        t=get(api+sep+"ac=videolist&pg=1").read().decode("utf-8","ignore"); j=jload(t)
        lst=j.get("list") or []
        for it in lst[:3]:
            pu=it.get("vod_play_url") or ""
            for g in [x for x in pu.split("$$$") if x.strip()]:
                u=g.split("#")[0].split("$")[-1]
                if not u.startswith("http"): continue
                try:
                    d,st=dur_of(u)
                    if d:
                        r["sec"]=d; r["v"]="短引流(<600s)" if d<600 else "正常片(>=600s)"
                        return r
                    err=st
                except Exception as e: err=type(e).__name__
    except Exception as e: err="api:"+type(e).__name__
    r["v"]="测不到"; r["err"]=err
    return r
def main():
    old=json.load(open(os.path.join(DIST,"dur_probe.json"),encoding="utf-8"))
    todo=[r for r in old["rows"] if r["v"] in ("短引流(<600s)","测不到") and r["sec"]==0]
    ss,seen=[],set()
    for f in glob.glob(os.path.join(DIST,"collect3","*.json")):
        for s in json.load(open(f,encoding="utf-8")).get("sites",[]):
            if s["api"] in {x["api"] for x in todo} and s["api"] not in seen:
                seen.add(s["api"]); ss.append(s)
    print("补测", len(ss))
    new={}
    with cf.ThreadPoolExecutor(max_workers=22) as ex:
        for r in ex.map(one, ss):
            if r["v"]!="测不到": new[r["api"]]=r
    print("补到时长", len(new))
    for a,r in list(new.items())[:3]: print("  ",r["sec"],r["name"])
    rows=[]
    for r in old["rows"]:
        if r["api"] in new: rows.append(new[r["api"]])
        else: rows.append(r)
    c=Counter(r["v"] for r in rows)
    json.dump({"total":len(rows),"stat":dict(c),"rows":rows},
        open(os.path.join(DIST,"dur_probe2.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    print(dict(c))
    short=sorted([r for r in rows if r["v"]=="短引流(<600s)"], key=lambda x:x["sec"])
    print("\n=== 短引流（源端只给提示片）%d 个 ==="%len(short))
    for r in short: print(f"  {r['sec']:>4}s  {r['name'][:24]}")
if __name__=="__main__": main()
