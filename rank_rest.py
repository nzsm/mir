# -*- coding: utf-8 -*-
"""rank_rest.py —— 补测 csp 规则站与 PY/JS 脚本站的响应速度"""
import json,os,glob,time,re,urllib.request,urllib.parse,concurrent.futures as cf
from collections import Counter
DIST=os.path.join(os.path.dirname(os.path.abspath(__file__)),"dist")
UA={"User-Agent":"Mozilla/5.0 (Linux; Android 10) Chrome/100 Mobile"}
def safe(u): return urllib.parse.quote(u,safe=":/?#[]@!$&'()*+,;=/%")
def timed(u,t=9):
    s=time.monotonic()
    r=urllib.request.urlopen(urllib.request.Request(safe(u),headers=UA),timeout=t)
    b=r.read(120000); return int((time.monotonic()-s)*1000), len(b)
def one(s):
    a=str(s.get("api","")).strip()
    r={"name":s.get("name"),"api":a,"kind":"","ms":0,"bytes":0,"st":""}
    url=None
    if a.startswith("csp_"):
        r["kind"]="csp"
        e=s.get("ext")
        if isinstance(e,str) and e.startswith("http"): url=e
        elif isinstance(e,dict):
            for k in ("url","host","api","site"):
                v=e.get(k)
                if isinstance(v,str) and v.startswith("http"): url=v; break
        if not url: r["st"]="无规则地址"; return r
    elif a.endswith((".py",".js")) or a.startswith(("py_","js_")):
        r["kind"]="script"
        if a.startswith("http"): url=a
        else: r["st"]="非直链"; return r
    try:
        ms,n=timed(url); r["ms"]=ms; r["bytes"]=n; r["st"]="ok"
    except Exception as e: r["st"]="死:"+type(e).__name__
    return r
def main():
    ss=[]; seen=set()
    for f in glob.glob(os.path.join(DIST,"my_lib","*.json")):
        for s in json.load(open(f,encoding="utf-8")).get("sites",[]):
            a=str(s.get("api","")).strip()
            if a.startswith("csp_") or a.endswith((".py",".js")) or a.startswith(("py_","js_")):
                if a in seen: continue
                seen.add(a); ss.append(s)
    print("待测",len(ss),"（csp 规则 + PY/JS 脚本）")
    res=[]
    with cf.ThreadPoolExecutor(max_workers=10) as ex:
        for r in ex.map(one,ss): res.append(r)
    print(dict(Counter((r["kind"],r["st"][:14]) for r in res)))
    ok=[r for r in res if r["st"]=="ok"]
    ok.sort(key=lambda x:x["ms"])
    print("\n可测通",len(ok),"个")
    for i,r in enumerate(ok[:12],1): print(f"{i:>2}. {r['ms']:>5}ms {r['kind']:>6} {r['bytes']:>6}B  {str(r['name'])[:20]}")
    json.dump({"total":len(res),"rows":res},open(os.path.join(DIST,"speed_rest.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
if __name__=="__main__": main()
