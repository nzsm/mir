# -*- coding: utf-8 -*-
"""rank_speed.py —— 真实测速排序：首页/片单/m3u8/首分片 四段计时，出分档榜单"""
import json,os,glob,re,time,urllib.request,urllib.parse,concurrent.futures as cf
from collections import Counter
ROOT=os.path.dirname(os.path.abspath(__file__)); DIST=os.path.join(ROOT,"dist")
UA={"User-Agent":"Mozilla/5.0 (Linux; Android 10) Chrome/100 Mobile"}
def safe(u): return urllib.parse.quote(u,safe=":/?#[]@!$&'()*+,;=%")
def timed(u,t=10):
    s=time.monotonic()
    r=urllib.request.urlopen(urllib.request.Request(safe(u),headers=UA),timeout=t)
    b=r.read(200000)
    return int((time.monotonic()-s)*1000), b
def jload(t):
    i=t.find("{")
    if i<0: return {}
    try: return json.JSONDecoder().raw_decode(t[i:])[0]
    except Exception: return {}
def join(base,s):
    if s.startswith("http"): return s
    p=urllib.parse.urlsplit(base); h=f"{p.scheme}://{p.netloc}"
    return h+s if s.startswith("/") else base.rsplit("/",1)[0]+"/"+s
def one(s):
    r={"name":s.get("name"),"api":s["api"],"home":0,"list":0,"m3u8":0,"seg":0,"sec":0,"verdict":""}
    api=s["api"].strip(); sep="&" if "?" in api else "?"
    try:
        ms,b=timed(api+sep+"ac=class"); r["home"]=ms
        j=jload(b.decode("utf-8","ignore"))
        if not (j.get("class") or []): r["verdict"]="无分类"; return r
        ms,b=timed(api+sep+"ac=videolist&pg=1"); r["list"]=ms
        j2=jload(b.decode("utf-8","ignore"))
        lst=j2.get("list") or []
        if not lst: r["verdict"]="无片"; return r
        pu=lst[0].get("vod_play_url") or ""
        lines=[g for g in pu.split("$$$") if g.strip()]
        if not lines: r["verdict"]="无地址"; return r
        u=lines[0].split("#")[0].split("$")[-1]
        if not u.startswith("http"): r["verdict"]="地址异常"; return r
        ms,b=timed(u); r["m3u8"]=ms
        m=b.decode("utf-8","ignore")
        if "#EXTM3U" not in m: r["verdict"]="非m3u8"; return r
        durs=[float(x) for x in re.findall(r"#EXTINF:\s*([\d.]+)",m)]
        if durs: r["sec"]=int(sum(durs))
        segs=[l.strip() for l in m.splitlines() if l.strip() and not l.startswith("#")]
        if segs:
            s1=segs[len(segs)//2] if len(segs)>2 else segs[0]
            s1=s1 if s1.startswith("http") else join(u,s1)
            if ".m3u8" in s1.lower():
                try:
                    ms,b2=timed(s1); r["m3u8"]+=ms
                    segs2=[l.strip() for l in b2.decode("utf-8","ignore").splitlines() if l.strip() and not l.startswith("#")]
                    if segs2:
                        s1=segs2[0] if segs2[0].startswith("http") else join(s1,segs2[0])
                except Exception: pass
            if not s1.lower().endswith(".m3u8"):
                try:
                    r["seg"]=timed(s1)[0]
                except Exception: pass
        tot=r["home"]+r["list"]+r["m3u8"]+r["seg"]
        if r["sec"] and r["sec"]<600: r["verdict"]="引流"
        elif r["home"]==0: r["verdict"]="首页0"
        else: r["verdict"]="ok"
        r["total"]=tot
    except Exception as e:
        r["verdict"]="死:"+type(e).__name__
    return r
def main():
    ss,seen=[],set()
    for f in glob.glob(os.path.join(DIST,"my_lib","*.json")):
        j=json.load(open(f,encoding="utf-8"))
        for s in j.get("sites",[]):
            a=str(s.get("api","")).strip()
            if not a.startswith("http") or a in seen: continue
            seen.add(a); ss.append(s)
    print("参与测速",len(ss),"个采集站")
    res=[]
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for r in ex.map(one,ss): res.append(r)
    print(dict(Counter(r["verdict"] for r in res)))
    ok=[r for r in res if r["verdict"]=="ok" and r.get("total")]
    ok.sort(key=lambda x:x["total"])
    for r in ok:
        t=r["total"]
        r["grade"]="A 流畅" if t<1500 else "B 可用" if t<3000 else "C 偏慢" if t<6000 else "D 很慢"
    print("\n分档:",dict(Counter(r["grade"] for r in ok)))
    json.dump({"total":len(res),"ok":len(ok),"rows":res},
        open(os.path.join(DIST,"speed_rank.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    md=["# 速度榜单（实测）","",
        f"参与 {len(ss)} 个采集站，四段计时：首页 / 片单 / m3u8 / 首分片。",
        f"能测通的 {len(ok)} 个，按总耗时排序。","",
        "| 档 | 总耗时 |","|---|---|",
        "| A 流畅 | < 1500ms |","| B 可用 | 1500~3000ms |",
        "| C 偏慢 | 3000~6000ms |","| D 很慢 | > 6000ms |","",
        "## 完整榜单","","| # | 档 | 总耗时 | 首页 | 片单 | m3u8 | 分片 | 片长 | 站名 |","|---|---|---|---|---|---|---|---|---|"]
    for i,r in enumerate(ok,1):
        md.append(f"| {i} | {r['grade']} | {r['total']}ms | {r['home']} | {r['list']} | {r['m3u8']} | {r['seg']} | {r['sec']}s | {str(r['name']).replace('|','\\|')} |")
    open(os.path.join(DIST,"speed_rank.md"),"w",encoding="utf-8").write("\n".join(md))
    print("\n=== 前 15 名 ===")
    for i,r in enumerate(ok[:15],1):
        print(f"{i:>2}. {r['grade']} {r['total']:>5}ms  首页{r['home']:>4} 分片{r['seg']:>4} 片长{r['sec']:>5}s  {r['name'][:20]}")
if __name__=="__main__": main()
