# -*- coding: utf-8 -*-
import json,os,glob,urllib.parse,collections
BASE='https://raw.githubusercontent.com/nzsm/mir/main/dist'
def host(a):
    try: return (urllib.parse.urlparse(a).hostname or '').lower()
    except: return ''
PAT=[('阿里云盘',['aliyundrive','alipan']),('夸克云盘',['quark']),
('其他网盘',['189','115','123pan','drive.uc','xunlei','thunder','pikpak'])]
def pan(s):
    h=host(s['api'])+' '+s['name']
    for n,ks in PAT:
        if any(k in h for k in ks): return n
    nm=s['name']
    if '夸克' in nm: return '夸克云盘'
    if '阿里' in nm: return '阿里云盘'
    if '迅雷' in nm or '115' in nm: return '其他网盘'
    return ''
def mag(s): return '磁力' in s['name'] or 'cilizhizhu' in host(s['api']) or 'ciliba' in host(s['api'])
def nd_kind(s):
    if mag(s): return '磁力'
    p=pan(s)
    if p: return p
    n=s['name']
    if any(k in n for k in ['网盘','[盘]','|盘','盘搜','云搜','搜盘']): return '网盘分享搜索'
    return ''
os.makedirs('dist/film_lib',exist_ok=True); os.makedirs('dist/nd_lib',exist_ok=True)
nd=collections.defaultdict(list); film_repos=[]; film_total=0
for f in sorted(glob.glob('dist/my_lib/*.json')):
    j=json.load(open(f,encoding='utf-8')); fn=os.path.basename(f)
    keep=[]
    for s in j.get('sites',[]):
        k=nd_kind(s)
        if k: nd[k].append(s)
        else: keep.append(s)
    if keep:
        j2=dict(j); j2['sites']=keep
        open(os.path.join('dist/film_lib',fn),'w',encoding='utf-8').write(json.dumps(j2,ensure_ascii=False,indent=1))
        film_repos.append({'name':j.get('name') or fn[:-5],'url':f'{BASE}/film_lib/{fn}'}); film_total+=len(keep)
NDN={'阿里云盘':'nd_ali','夸克云盘':'nd_quark','其他网盘':'nd_other','网盘分享搜索':'nd_pan','磁力':'nd_mag'}
nd_repos=[]; nd_total=0
for k,v in nd.items():
    fn=NDN[k]+'.json'
    open(os.path.join('dist/nd_lib',fn),'w',encoding='utf-8').write(json.dumps({'name':k,'sites':v},ensure_ascii=False,indent=1))
    nd_repos.append({'name':k,'url':f'{BASE}/nd_lib/{fn}'}); nd_total+=len(v)
    print(f"网盘仓 {k:8} {len(v):>4} 站 -> {fn}")
json.dump({'urls':film_repos},open('dist/film_index.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
json.dump({'urls':nd_repos},open('dist/nd_index.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
print(f"\n影视入口：{len(film_repos)} 仓 {film_total} 站 -> dist/film_index.json")
print(f"网盘入口：{len(nd_repos)} 仓 {nd_total} 站 -> dist/nd_index.json")
print("合计",film_total+nd_total,"应=2052")
