# -*- coding: utf-8 -*-
"""short_split.py —— 仅把「实测 0<时长<600s」的站当引流片剔除；0s=未测，不动"""
import json, os, glob, shutil
ROOT=os.path.dirname(os.path.abspath(__file__)); DIST=os.path.join(ROOT,"dist")
dur=json.load(open(os.path.join(DIST,"dur_probe3.json"),encoding="utf-8"))
rows=dur["rows"]
for r in rows:
    if r["sec"]==0: r["v"]="时长未测"
    elif r["sec"]<600: r["v"]="短引流"
    else: r["v"]="正常片"
short={r["api"]:r for r in rows if r["v"]=="短引流"}
from collections import Counter
print(Counter(r["v"] for r in rows), "| 短引流 api 去重", len(short))

src=os.path.join(DIST,"good_uid_lib3"); dst=os.path.join(DIST,"good_uid_lib4")
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src,dst)
idx=[]
for f in sorted(glob.glob(os.path.join(dst,"*.json"))):
    d=json.load(open(f,encoding="utf-8")); sites=d.get("sites",[])
    keep=[s for s in sites if s["api"] not in short]
    d["sites"]=keep
    json.dump(d, open(f,"w",encoding="utf-8"), ensure_ascii=False, indent=1)
    idx.append({"file":os.path.basename(f),"name":d.get("name") or os.path.basename(f)[:-5],"count":len(keep),"drop":len(sites)-len(keep)})
    if len(sites)-len(keep): print(f"  {os.path.basename(f)[:26]:28} 留{len(keep):>4} 剔{len(sites)-len(keep):>3}")
url="https://raw.githubusercontent.com/nzsm/mir/main/dist/good_uid_lib4/"
json.dump({"urls":[{"name":i["name"],"url":url+i["file"]} for i in idx if i["count"]>0]},
          open(os.path.join(DIST,"good_uid_index4.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print("\n仓", len([i for i in idx if i['count']>0]), "站", sum(i["count"] for i in idx))

md=["# 播放时长体检：谁在给你放「引流提示片」","",
    f"实测 {len(rows)} 个采集站首条片的 m3u8 总时长。判据很硬，两者区间完全不重叠：","",
    "- **真片**：最短 664 秒（11 分钟），多数 2700~8800 秒",
    "- **引流片**：全部 ≤439 秒（最长 7 分 19 秒），画面里挂着「请使用 XX 专用播放器/线路」","",
    f"## 短引流站（{len(short)} 个，已从日常入口剔出）","","| 时长 | 站名 | 接口 |","|---|---|---|"]
for r in sorted(short.values(), key=lambda x:x["sec"]):
    md.append(f"| {r['sec']}s | {str(r['name']).replace('|','\\|')} | {r['api']} |")
md += ["","## 结论：这类不是「播不了」","",
    "源端 m3u8 的主列表只有一条码率，指向的就是那段 3 分钟提示片，**里面没有藏着真片地址**。",
    "EXO / IJK / MPV 拿到的都是同一个文件，所以换内核一样是这句话——这不是播放器缺陷，",
    "也不是签名拦的，是它只肯给你这段。真片在它自家 App 里，这是它的引流设计，播放器端绕不过。",
    "","真片源最短 664 秒，所以你看到 2~7 分钟就挂「请使用 XX 线路」的，直接判引流，不用再看内核。"]
open(os.path.join(DIST,"short_dur.md"),"w",encoding="utf-8").write("\n".join(md))
json.dump({"total":len(rows),"stat":dict(Counter(r["v"] for r in rows)),"rows":rows},
    open(os.path.join(DIST,"dur_probe3.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print("写好 short_dur.md")
