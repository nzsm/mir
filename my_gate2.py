# -*- coding: utf-8 -*-
"""my_gate2.py —— 个人入口门禁 v2：上游更新后自动重算，新站现场实测再决定收不收
   1) 空壳/畸形 → 不收   2) 有实测 → 按实测   3) 无实测 → 现场测时长（<600s 不收）"""
import json,os,glob,re,shutil,collections,urllib.request,urllib.parse,concurrent.futures as cf
ROOT=os.path.dirname(os.path.abspath(__file__)); DIST=os.path.join(ROOT,"dist")
UA={"User-Agent":"Mozilla/5.0 (Linux; Android 10) Chrome/100 Mobile"}
SHELL=('LiteApple','Xpg','Wexxpgtv','WexAiPingGuo','HBPguo')
JAR_XPG="https://raw.githubusercontent.com/nzsm/mir/main/mirror/_engines/fenghuang.jar"
JAR_APPLE="https://raw.githubusercontent.com/nzsm/mir/main/mirror/xiaohuonihao__baohe/lib/ap.jar"
NEW_PROBE_LIMIT=int(os.environ.get("GATE_PROBE_LIMIT","300"))   # 每次最多现场测多少新站
def safe(u): return urllib.parse.quote(u,safe=":/?#[]@!$&'()*+,;=%")
def get(u,t=9): return urllib.request.urlopen(urllib.request.Request(safe(u),headers=UA),timeout=t)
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
    if "#EXTM3U" not in m: return None
    d=[float(x) for x in re.findall(r"#EXTINF:\s*([\d.]+)",m)]
    if d: return int(sum(d))
    if depth>=2: return None
    for s in [l.strip() for l in m.splitlines() if l.strip() and not l.startswith("#")][:1]:
        try:
            r=dur(join(u,s),depth+1)
            if r: return r
        except Exception: pass
    return None
def probe(api):
    sep="&" if "?" in api else "?"
    try:
        j=jload(get(api+sep+"ac=videolist&pg=1").read().decode("utf-8","ignore"))
        for it in (j.get("list") or [])[:2]:
            pu=it.get("vod_play_url") or ""
            for g in [x for x in pu.split("$$$") if x.strip()]:
                u=g.split("#")[0].split("$")[-1]
                if not u.startswith("http"): continue
                try:
                    d=dur(u)
                    if d: return d
                except Exception: pass
    except Exception: pass
    return None

def main():
    dur_file=os.path.join(DIST,"dur_probe3.json")
    known={}
    if os.path.exists(dur_file):
        for r in json.load(open(dur_file,encoding="utf-8"))["rows"]:
            if r["sec"]: known[r["api"]]=r["sec"]
    rule_ok=set()
    rp=os.path.join(DIST,"csp_rule_probe3.json")
    if os.path.exists(rp):
        for r in json.load(open(rp,encoding="utf-8"))["rows"]:
            if r.get("status")=="ok": rule_ok.add(r.get("key"))
    print("规则实测可达站", len(rule_ok))
    bad={a for a,s in known.items() if s<600}
    good={a for a,s in known.items() if s>=600}

    # 收集候选（全量 110 仓）
    cands=[]; shells=0; mal=0; short=0
    for f in sorted(glob.glob(os.path.join(DIST,"uid_lib","*.json"))):
        j=json.load(open(f,encoding="utf-8"))
        for s in j.get("sites",[]):
            a=str(s.get("api","")).strip()
            if not a: mal+=1; continue
            if any(k in a for k in SHELL): shells+=1; continue   # 只计数，后面保留
            if a in bad: short+=1; continue
            ok_http=a.startswith("http")
            ok_misc=(a.startswith("csp_") or a.endswith((".py",".js")) or a.startswith("assets")
                     or a.startswith("py_") or a.startswith("js_"))
            if not (ok_http or ok_misc): mal+=1; continue
            cands.append((f,s))

    # 未知站现场实测
    unknown_apis=sorted({str(s["api"]).strip() for _,s in cands
                         if str(s["api"]).strip().startswith("http")
                         and str(s["api"]).strip() not in good
                         and str(s["api"]).strip() not in bad})
    unknown_apis=unknown_apis[:NEW_PROBE_LIMIT]
    print(f"候选 {len(cands)} 站；未知接口 {len(unknown_apis)} 个待现场实测")
    fresh={}
    if unknown_apis:
        with cf.ThreadPoolExecutor(max_workers=20) as ex:
            for api,sec in zip(unknown_apis, ex.map(probe, unknown_apis)):
                fresh[api]=sec
        got=sum(1 for v in fresh.values() if v)
        print(f"  实测拿到时长 {got} / {len(unknown_apis)}")
        for a,v in fresh.items():
            if v and v>=600: good.add(a)
            elif v and v<600: bad.add(a)

    out_dir=os.path.join(DIST,"my_lib")
    if os.path.isdir(out_dir): shutil.rmtree(out_dir)
    os.makedirs(out_dir)
    idx=[]; total=0; st=collections.Counter()
    for f in sorted(glob.glob(os.path.join(DIST,"uid_lib","*.json"))):
        j=json.load(open(f,encoding="utf-8")); keep=[]
        for s in j.get("sites",[]):
            a=str(s.get("api","")).strip()
            if a in bad: st["引流不收"]+=1; continue
            if any(k in a for k in SHELL):
                s2=dict(s)
                if "Xpg" in a or "Wexxpgtv" in a or "WexAiPingGuo" in a:
                    s2["jar"]=JAR_XPG; s2["_note"]="补Xpg类"
                elif "LiteApple" in a:
                    s2["jar"]=JAR_APPLE; s2["_note"]="补LiteApple类,域名与签名由类自带"
                else:
                    s2["jar"]=JAR_APPLE; s2["_note"]="尝试LiteApple类兜底"
                keep.append(s2); st["壳站保留"]+=1; continue
            if a.startswith("http"):
                if a in good: keep.append(s); st["真片收"]+=1
                else: st["未实测待验"]+=1
                continue
            if a.startswith("csp_"):
                k=str(s.get("key") or "")
                if k in rule_ok or k.split("_",1)[-1] in rule_ok: keep.append(s); st["规则可达收"]+=1
                else: st["规则不可达不收"]+=1
                continue
            if a.startswith("assets") or a.startswith(("py_","js_")) or a.endswith((".py",".js")) or a.startswith("http") and a.endswith((".py",".js")):
                keep.append(s); st["PY/JS收"]+=1; continue
            st["畸形不收"]+=1
        if not keep: continue
        d={"name": j.get("name") or os.path.basename(f)[:-5], "sites": keep}
        if j.get("spider"): d["spider"]=j["spider"]
        json.dump(d,open(os.path.join(out_dir,os.path.basename(f)),"w",encoding="utf-8"),
                  ensure_ascii=False,indent=1)
        idx.append({"file":os.path.basename(f),"name":d["name"],"count":len(keep)}); total+=len(keep)
    url="https://raw.githubusercontent.com/nzsm/mir/main/dist/my_lib/"
    json.dump({"urls":[{"name":i["name"],"url":url+i["file"]} for i in idx]},
        open(os.path.join(DIST,"my_index.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    json.dump(dict(st),open(os.path.join(DIST,"my_gate_stat.json"),"w",encoding="utf-8"),
              ensure_ascii=False,indent=1)
    print(f"结果：{total} 站 / {len(idx)} 仓  {dict(st)}")
if __name__=="__main__": main()
