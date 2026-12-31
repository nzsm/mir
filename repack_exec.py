# -*- coding: utf-8 -*-
import json,glob,zipfile,os,re,shutil,collections
BASE='https://raw.githubusercontent.com/nzsm/mir/main'
GUARD=('.guard','wexguard','fishguard','xmguard','ftyguard','okdexguard','libstub')
def shellish(p):
    try: return any(g in n.lower() for n in zipfile.ZipFile(p).namelist() for g in GUARD)
    except Exception: return True
allj=set(glob.glob('mirror/**/*.jar',recursive=True)) | set(glob.glob('mirror/_engines/*.jar'))
dex={}
for j in allj:
    if shellish(j): continue
    try:
        z=zipfile.ZipFile(j); dex[j]=b''.join(z.read(n) for n in z.namelist() if n.endswith('.dex'))
    except Exception: pass
def has(p,c): return p in dex and ('Lcom/github/catvod/spider/%s;'%c).encode() in dex[p]
def local(url):
    if not url: return None
    fn=url.split('?')[0].rstrip('/').split('/')[-1]
    for p in [os.path.join('mirror/_engines',fn)]+glob.glob('mirror/**/'+fn,recursive=True):
        if os.path.exists(p): return p
    return None
MAP={'DoubanGuard':'Douban','Xb6vGuard':'Xb6v','WexXb6vGuard':'Xb6v'}
plan=json.load(open('dist/repack_plan.json',encoding='utf-8'))
# 逐仓逐站判定
moves=collections.defaultdict(list)   # packpath -> [(原file,kind,site)]
dead=[]
repo_sites={}
for r in plan:
    d='dist/film_lib/' if r['kind']=='影视' else 'dist/nd_lib/'
    j=json.load(open(d+r['file'],encoding='utf-8'))
    cur=local(j.get('spider'))
    keep=[]
    for s in j['sites']:
        a=str(s.get('api',''))
        if not a.startswith('csp_'):
            keep.append(s); continue
        c=a[4:]
        if cur and has(cur,c):
            keep.append(s); continue
        plain=MAP.get(c)
        use_c=plain if (plain and any(has(p,plain) for p in dex)) else c
        best=None
        if any(has(p,use_c) for p in dex):
            for p in dex:
                if has(p,use_c) and (best is None or os.path.getsize(p)<os.path.getsize(best)): best=p
        if best is None:
            dead.append((r['file'],r['kind'],s)); keep.append(s); continue
        s2=dict(s); s2['api']='csp_'+use_c
        moves[best].append((r['file'],r['kind'],s2))
    repo_sites[r['file']]=(d,r,keep,j)
print("分组",len(moves),"无解",len(dead))
for p,ss in sorted(moves.items(),key=lambda x:-len(x[1])):
    print(f"  {os.path.basename(p):36} {len(ss):>3}站")
# 写子仓
newrepos=[]; idx=0
for p,ss in moves.items():
    base=os.path.basename(p)
    dst=os.path.join('mirror/_engines',f'pk{idx:02d}_{base}')
    if not os.path.exists(dst): shutil.copy2(p,dst)
    nm=ss[0][2]['name']+f"等{len(ss)}站"
    cfg={'name':nm,'sites':[x[2] for x in ss],'spider':f'{BASE}/mirror/_engines/{os.path.basename(dst)}'}
    fn=f'pk{idx:02d}.json'
    json.dump(cfg,open('dist/film_lib/'+fn,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
    newrepos.append({'name':nm,'url':f'{BASE}/dist/film_lib/{fn}','kind':ss[0][1]})
    idx+=1
# 回写原仓（移除被移走站）
for f,(d,r,keep,j) in repo_sites.items():
    if len(keep)!=len(j['sites']):
        j['sites']=keep
        json.dump(j,open(d+f,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
json.dump(newrepos,open('dist/pk_repos.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
print("新仓",len(newrepos),"无解站",len(dead))
for f,k,s in dead: print("   无解:",s['name'])
