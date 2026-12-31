# -*- coding: utf-8 -*-
"""find_movie.py —— 按片名反查是哪一站、给出真实播放地址与时长"""
import json,os,glob,re,urllib.request,urllib.parse,sys,concurrent.futures as cf
ROOT=os.path.dirname(os.path.abspath(__file__)); DIST=os.path.join(ROOT,"dist")
UA={"User-Agent":"Mozilla/5.0 (Linux; Android 10) Chrome/100 Mobile"}
KW=sys.argv[1] if len(sys.argv)>1 else "平行与垂直"
def safe(u): return urllib.parse.quote(u,safe=":/?#[]@!$&'()*+,;=%")
def get(u,t=10): return urllib.request.urlopen(urllib.request.Request(safe(u),headers=UA),timeout=t)
def jload(t):
    i=t.find("{")
    if i<0: return {}
    try: return json.JSONDecoder().raw_decode(t[i:])[0]
    except Exception: return {}
def join(base,s):
    if s.startswith("http"): return s
    p=urllib.parse.urlsplit(base); h=f"{p.scheme}://{p.netloc}"
    return h+s if s.startswith("/") else base.rsplit("/",1)[0]+"/"+s
def dur(u,depth=0):
    m=get(u).read(600000).decode("utf-8","ignore")
    if "#EXTM3U" not in m: return None,"非m3u8"
    d=[float(x) for x in re.findall(r"#EXTINF:\s*([\d.]+)",m)]
    if d: return int(sum(d)),"ok"
    if depth>=2: return None,"无EXTINF"
    for s in [l.strip() for l in m.splitlines() if l.strip() and not l.startswith("#")][:1]:
        try:
            r,st=dur(join(u,s),depth+1)
            if r: return r,"ok"
        except Exception: pass
    return None,"子列表空"
def one(s):
    api=s["api"].strip(); sep="&" if "?" in api else "?"
    out=[]
    try:
        j=jload(get(api+sep+"ac=videolist&wd="+urllib.parse.quote(KW)).read().decode("utf-8","ignore"))
        for it in (j.get("list") or [])[:2]:
            pu=it.get("vod_play_url") or ""
            lines=[g for g in pu.split("$$$") if g.strip()]
            u=""; 
            if lines:
                u=lines[0].split("#")[0].split("$")[-1]
            sec,st=0,""
            if u.startswith("http"):
                try: sec,st=dur(u)
                except Exception as e: st=type(e).__name__
            out.append({"site":s["name"],"api":api,"movie":it.get("vod_name"),
                        "pic":it.get("vod_pic"),"url":u,"sec":sec,"st":st})
    except Exception as e: pass
    return out
def main():
    ss,seen=[],set()
    for f in glob.glob(os.path.join(DIST,"collect3","*.json")):
        for s in json.load(open(f,encoding="utf-8")).get("sites",[]):
            if s["api"] in seen or not str(s["api"]).startswith("http"): continue
            seen.add(s["api"]); ss.append(s)
    print("搜索",len(ss),"站，关键词",KW)
    res=[]
    with cf.ThreadPoolExecutor(max_workers=22) as ex:
        for r in ex.map(one,ss):
            res+=r
    print("命中",len(res),"条")
    for r in sorted(res,key=lambda x:-(x["sec"] or 0)):
        print(f"  [{r['site'][:16]}] {str(r['movie'])[:20]:22} 时长={r['sec']}s 状态={r['st']}")
        print(f"      地址 {r['url'][:110]}")
    json.dump(res,open(os.path.join(DIST,"find_movie.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
if __name__=="__main__": main()
