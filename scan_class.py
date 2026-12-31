# -*- coding: utf-8 -*-
"""scan_class.py —— 扫全仓引擎包 dex 内部字符串，找 LiteApple/苹果 相关类"""
import zipfile,glob,os,re,sys,json
TARGET=sys.argv[1] if len(sys.argv)>1 else "LiteApple"
files=[f for f in glob.glob('mirror/**/*',recursive=True) if os.path.isfile(f) and os.path.getsize(f)>300000]
print("候选包",len(files))
hits=[]
for f in files:
    if not zipfile.is_zipfile(f): continue
    try:
        z=zipfile.ZipFile(f)
        dex=[n for n in z.namelist() if n.endswith('.dex')]
        if not dex: continue
        blob=b"".join(z.read(n) for n in dex[:3])
    except Exception: continue
    if TARGET.encode() in blob:
        cls=sorted(set(re.findall(rb"Lcom/[a-zA-Z0-9/_$]*"+TARGET.encode()+rb"[a-zA-Z0-9_$]*", blob)))
        hits.append({"file":f,"size":os.path.getsize(f),"dex":dex,"classes":[c.decode('utf-8','ignore') for c in cls]})
        print(f"\n命中 {f} ({os.path.getsize(f)}B)")
        for c in cls[:8]: print("   ",c.decode('utf-8','ignore'))
json.dump(hits,open('dist/class_scan_%s.json'%TARGET,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
print("\n共命中",len(hits),"个包")
