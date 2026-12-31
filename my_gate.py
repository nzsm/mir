# -*- coding: utf-8 -*-
"""my_gate.py —— 个人入口门禁：只放【实测能出真片】+【结构合规】的站，源仓一个不动"""
import json,os,glob,shutil,collections
ROOT=os.path.dirname(os.path.abspath(__file__)); DIST=os.path.join(ROOT,"dist")
dur=json.load(open(os.path.join(DIST,"dur_probe3.json"),encoding="utf-8"))
GOOD={r["api"]:r for r in dur["rows"] if r["v"]=="正常片"}       # 实测真片
SHORT={r["api"]:r for r in dur["rows"] if r["v"]=="短引流"}      # 实测引流
SHELL=('LiteApple','Xpg','Wexxpgtv','WexAiPingGuo','HBPguo')
print("实测真片站",len(GOOD),"引流站",len(SHORT))

# 在 110 仓全量里找这些 api 的站，按仓归组
pool=glob.glob(os.path.join(DIST,"uid_lib","*.json"))
out_dir=os.path.join(DIST,"my_lib")
if os.path.isdir(out_dir): shutil.rmtree(out_dir)
os.makedirs(out_dir)

idx=[]; total=0; stat=collections.Counter()
for f in sorted(pool):
    j=json.load(open(f,encoding="utf-8")); sites=j.get("sites",[])
    keep=[]
    for s in sites:
        a=str(s.get("api",""))
        if a in GOOD:
            keep.append(s); stat["真片"]+=1
        elif a in SHORT:
            stat["引流剔"]+=1
        elif any(k in a for k in SHELL):
            stat["空壳剔"]+=1
        elif not a.strip() or (not a.startswith("http") and not a.startswith("csp_") and not a.endswith((".py",".js")) and not a.startswith("assets")):
            stat["畸形剔"]+=1
    if not keep: continue
    d={"name": j.get("name") or os.path.basename(f)[:-5], "sites": keep}
    if j.get("spider"): d["spider"]=j["spider"]
    dst=os.path.join(out_dir, os.path.basename(f))
    json.dump(d,open(dst,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    idx.append({"file":os.path.basename(f),"name":d["name"],"count":len(keep)})
    total+=len(keep)
    print(f"  {d['name'][:26]:28} {len(keep):>4} 站")
print("\n合计",total,"站 /",len(idx),"仓", dict(stat))
url="https://raw.githubusercontent.com/nzsm/mir/main/dist/my_lib/"
json.dump({"urls":[{"name":i["name"],"url":url+i["file"]} for i in idx]},
    open(os.path.join(DIST,"my_index.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
