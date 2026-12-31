# -*- coding: utf-8 -*-
"""fast_build.py —— 速度榜按【站】排（不再按接口去重），同接口的多站名一起上榜"""
import json,os,glob
DIST=os.path.join(os.path.dirname(os.path.abspath(__file__)),"dist")
sp=json.load(open(os.path.join(DIST,"speed_rank.json"),encoding="utf-8"))
api_s={}
for r in sp["rows"]:
    if r["verdict"]!="ok": continue
    api_s.setdefault(r["api"],{"home":r["home"],"play":r["m3u8"]+r["seg"],"sec":r["sec"]})
rest=json.load(open(os.path.join(DIST,"speed_rest.json"),encoding="utf-8"))
rest_s={r["api"]:r["ms"] for r in rest["rows"] if r["st"]=="ok"}
sites=[]
for f in sorted(glob.glob(os.path.join(DIST,"my_lib","*.json"))):
    j=json.load(open(f,encoding="utf-8"))
    for s in j.get("sites",[]):
        sites.append((j.get("name"),s))
print("个人入口站数",len(sites))
A,B,C,D=[],[],[],[]
for rep,s in sites:
    a=str(s.get("api","")).strip()
    if a in api_s:
        t=api_s[a]["home"]+api_s[a]["play"]
        rank=(0,t)
        (A if t<2500 else B if t<4500 else C if t<7000 else D).append((rank,rep,s,api_s[a]))
    elif a in rest_s:
        t=rest_s[a]; rank=(1,t)
        (A if t<2500 else B if t<4500 else C if t<7000 else D).append((rank,rep,s,{"ms":t}))
print("上得了榜:",len(A)+len(B)+len(C)+len(D),f"(A {len(A)} B {len(B)} C {len(C)} D {len(D)})")
out=[]
for grp,tag in ((A,"A"),(B,"B"),(C,"C"),(D,"D")):
    grp.sort(key=lambda x:x[0])
    for rank,rep,s,info in grp:
        t=dict(s); t["key"]=("sp%s%03d"%(tag,len(out))); out.append(t)
os.makedirs(os.path.join(DIST,"fast_lib"),exist_ok=True)
json.dump({"name":"速度优先榜","sites":out},
    open(os.path.join(DIST,"fast_lib","speed_top.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
json.dump({"urls":[{"name":"速度优先榜（%d站，A→D按实测排）"%len(out),
  "url":"https://raw.githubusercontent.com/nzsm/mir/main/dist/fast_lib/speed_top.json"}]},
  open(os.path.join(DIST,"fast_index.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print("成榜",len(out),"站")
json.dump({"A":len(A),"B":len(B),"C":len(C),"D":len(D),"total":len(out)},
  open(os.path.join(DIST,"fast_stat.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
