# -*- coding: utf-8 -*-
import json,glob,zipfile,os,shutil
BASE='https://raw.githubusercontent.com/nzsm/mir/main'
GUARD=('.guard','wexguard','fishguard','xmguard','ftyguard','okdexguard','libstub')
def shellish(p):
    try: return any(g in n.lower() for n in zipfile.ZipFile(p).namelist() for g in GUARD)
    except Exception: return True
clean=[j for j in glob.glob('mirror/**/*.jar',recursive=True) if not shellish(j)]
dex={}
for j in clean:
    try:
        z=zipfile.ZipFile(j); dex[j]=b''.join(z.read(n) for n in z.namelist() if n.endswith('.dex'))
    except Exception: pass
MAP={'DoubanGuard':'Douban','NewDouBanGuard':'Douban','AppRJGuard':'AppRJ','WwysGuard':'Wwys',
'MuouGuard':'Muou','ShanDianGuard':'ShanDian','TianTianGuard':'TianTian','ConfigGuard':'Config',
'XpgGuard':'Xpg','WexNmysGuard':'WexNmys','WexleijingGuard':'Wexleijing','WexxpgtvGuard':'Wexxpgtv',
'Duanjuw':'Duanjuw','Web608':'Web608'}
TARGETS=['03a6211a751367_be2ad5.json','0408_jar_3be2f8.json','1773846486022a_198368.json',
'd9a7b9f8074eb7_66f6d0.json','ok_jar_69e658.json','spider_jar_2a9e99.json']
def packs_for(classes):
    if not classes: return set()
    inter=set(dex)
    for c in classes:
        t=('Lcom/github/catvod/spider/%s;'%c).encode()
        inter&={x for x,b in dex.items() if t in b}
    return inter
def pick(classes):
    cand=packs_for(classes)
    if not cand: return None
    # 选体积适中且含类最全的：按体积升序取第一个够大的
    return sorted(cand,key=lambda p:os.path.getsize(p))[0]
out=[]   # (仓名, 站点列表, 明文包路径 or None)
for f in TARGETS:
    j=json.load(open('dist/film_lib/'+f,encoding='utf-8'))
    solved=[]; dead=[]
    for s in j['sites']:
        cls=str(s.get('api',''))
        key=cls[4:] if cls.startswith('csp_') else ''
        plain=MAP.get(key)
        if plain and packs_for({plain}): solved.append((s,plain))
        else: dead.append((s,key))
    print(f"\n■ {f}  可救 {len(solved)}  无解 {len(dead)}")
    # 先试整组共用一包
    allc={p for _,p in solved}
    common=pick(allc) if solved else None
    if common:
        sites=[]
        for s,p in solved:
            s2=dict(s); s2['api']='csp_'+p; sites.append(s2)
        out.append((f"{sites[0]['name']}等{len(sites)}站（明文）",sites,common))
        print(f"   整仓共用包 -> {os.path.basename(common)}")
    else:
        byc={}
        for s,p in solved: byc.setdefault(p,[]).append(s)
        for p,ss in byc.items():
            pack=pick({p})
            sites=[]
            for s in ss:
                s2=dict(s); s2['api']='csp_'+p; sites.append(s2)
            out.append((f"{ss[0]['name']}等{len(ss)}站（明文{p}）",sites,pack))
            print(f"   {p:16} {len(ss)}站 -> {os.path.basename(pack)}")
    if dead:
        out.append((f"{dead[0][0]['name']}等{len(dead)}站（待重写）",[dict(s) for s,_ in dead],None))
        print(f"   待重写 {len(dead)}站: {[s['name'] for s,_ in dead]}")
# 写文件
newrepos=[]
for i,(name,sites,pack) in enumerate(out):
    fn=f"gz_{i:02d}.json"
    cfg={'name':name,'sites':sites}
    if pack:
        # 复制包到 _engines 用固定名，避免 relpath 变化
        base=os.path.basename(pack); dst=os.path.join('mirror/_engines','g_'+base)
        if not os.path.exists(dst): shutil.copy2(pack,dst)
        cfg['spider']=f'{BASE}/mirror/_engines/{os.path.basename(dst)}'
    json.dump(cfg,open('dist/film_lib/'+fn,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
    newrepos.append({'name':name,'url':f'{BASE}/dist/film_lib/{fn}'})
print(f"\n新仓 {len(newrepos)} 个")
json.dump(newrepos,open('dist/gz_repos.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
