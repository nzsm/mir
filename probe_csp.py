# -*- coding: utf-8 -*-
"""只测 csp 远程规则站：ext 里的规则地址能不能拉到、能不能解析"""
import json,os,glob,urllib.request,urllib.parse,concurrent.futures as cf
from collections import Counter
ROOT=os.path.dirname(os.path.abspath(__file__)); DIST=os.path.join(ROOT,"dist")
UA={"User-Agent":"Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/100 Mobile Safari/537.36"}
def safe(u): return urllib.parse.quote(u,safe=":/?#[]@!$&'()*+,;=%")
def get(u,t=10): return urllib.request.urlopen(urllib.request.Request(safe(u),headers=UA),timeout=t).read()
def pick(e):
    if not isinstance(e,str): return None
    t=e.strip()
    if t.startswith("$$$"):
        p=t.split("$$$"); u=p[1] if len(p)>1 else None
    elif t.startswith("http"): u=t.split("$$$")[0]
    else: u=None
    return u if u and u.startswith("http") else None
def probe(s):
    u=pick(s.get("ext"))
    if not u: return "skip",0
    try: b=get(u)
    except Exception as e: return "dead:"+type(e).__name__,0
    t=b.decode("utf-8","ignore")
    if "{" in t and "}" in t:
        try:
            json.loads(t[t.find("{"):t.rfind("}")+1]); return "ok",len(b)
        except ValueError: return "not-json",len(b)
    return "not-json",len(b)
ss=[]
seen=set()
for f in glob.glob(os.path.join(DIST,"class_lib2","*.json")):
    d=json.load(open(f,encoding="utf-8"))
    for s in d.get("sites",[]):
        if not str(s.get("api","")).startswith("csp_"): continue
        if not pick(s.get("ext")): continue
        k=(s.get("key"),s.get("api"))
        if k in seen: continue
        seen.add(k); ss.append(s)
print("测",len(ss),"个")
res=[]
with cf.ThreadPoolExecutor(max_workers=40) as ex:
    futs={ex.submit(probe,s):s for s in ss}
    for fu in cf.as_completed(futs,timeout=560):
        s=futs[fu]
        try: st,n=fu.result()
        except Exception as e: st,n="err",0
        res.append({"key":s.get("key"),"name":s.get("name"),"api":s.get("api"),"status":st,"size":n})
print(dict(Counter(r["status"] for r in res)))
json.dump({"total":len(res),"stat":dict(Counter(r["status"] for r in res)),"rows":res},
          open(os.path.join(DIST,"csp_rule_probe3.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
for st in ("dead:HTTPError","dead:URLError","not-json","dead:ValueError"):
    n=[r for r in res if r["status"]==st]
    if n: print(st,len(n),"例:",[(r["name"],r["api"]) for r in n[:4]])
