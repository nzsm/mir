# -*- coding: utf-8 -*-
"""rerank.py —— 拆成两个榜：浏览快慢(home) / 起播快慢(m3u8+首分片)"""
import json,os
from collections import Counter
DIST=os.path.join(os.path.dirname(os.path.abspath(__file__)),"dist")
d=json.load(open(os.path.join(DIST,"speed_rank.json"),encoding="utf-8"))
rows=[r for r in d["rows"] if r["verdict"]=="ok"]
def g_home(h): return "A" if h<800 else "B" if h<1500 else "C" if h<3000 else "D"
def g_play(p): return "A" if p<800 else "B" if p<2000 else "C" if p<4000 else "D"
for r in rows:
    r["play"]=r["m3u8"]+r["seg"]
    r["gh"]=g_home(r["home"]); r["gp"]=g_play(r["play"]) if r["play"] else "?"
    r["score"]=round(0.4*min(r["home"],5000)/5000+0.6*min(r["play"],8000)/8000,4) if r["play"] else 9

by_home=sorted([r for r in rows if r["home"]], key=lambda x:x["home"])
by_play=sorted([r for r in rows if r["play"]], key=lambda x:x["play"])
print("首页档:",dict(Counter(r["gh"] for r in by_home)))
print("起播档:",dict(Counter(r["gp"] for r in by_play)))
md=["# 速度榜单（实测，分开看）","",
    "四段计时的原始数据在 `dist/speed_rank.json`。但一次性等四段没有意义——",
    "你要的是两个数：**打开站多快**、**点了多快出画面**。所以拆成两个榜。","",
    f"能测通 {d['ok']} 个采集站；测不通的：无片 {sum(1 for r in d['rows'] if r['verdict']=='无片')}、"
    f"非m3u8 {sum(1 for r in d['rows'] if r['verdict']=='非m3u8')}、"
    f"死链 {sum(1 for r in d['rows'] if r['verdict'].startswith('死'))}、"
    f"无分类 {sum(1 for r in d['rows'] if r['verdict']=='无分类')}。","",
    "## 一、浏览榜（首页响应，越小越快）","",
    "| # | 档 | 首页 | 站名 | 接口 |","|---|---|---|---|---|"]
for i,r in enumerate(by_home[:40],1):
    md.append(f"| {i} | {r['gh']} | {r['home']}ms | {str(r['name']).replace('|','\\|')} | {r['api'][:52]} |")
md += ["","## 二、起播榜（m3u8 + 首分片，越小越快）","",
    "| # | 档 | 起播 | m3u8 | 分片 | 片长 | 站名 |","|---|---|---|---|---|---|---|"]
for i,r in enumerate(by_play[:40],1):
    md.append(f"| {i} | {r['gp']} | {r['play']}ms | {r['m3u8']} | {r['seg']} | {r['sec']}s | {str(r['name']).replace('|','\\|')} |")
md += ["","## 三、综合推荐（两项都不差，且片长是真片）","",
    "| # | 综合 | 首页 | 起播 | 片长 | 站名 |","|---|---|---|---|---|---|"]
best=[r for r in rows if r["play"] and r["sec"]>=600]
best.sort(key=lambda x:x["score"])
for i,r in enumerate(best[:30],1):
    md.append(f"| {i} | {r['score']} | {r['home']}ms | {r['play']}ms | {r['sec']}s | {str(r['name']).replace('|','\\|')} |")
open(os.path.join(DIST,"speed_rank.md"),"w",encoding="utf-8").write("\n".join(md))
json.dump({"home":[{k:r[k] for k in ("name","api","home","gh")} for r in by_home],
           "play":[{k:r[k] for k in ("name","api","m3u8","seg","play","gp","sec")} for r in by_play],
           "best":[{k:r[k] for k in ("name","api","home","play","sec","score")} for r in best]},
    open(os.path.join(DIST,"speed_rank_split.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print("\n=== 首页最快的 10 个 ===")
for i,r in enumerate(by_home[:10],1): print(f"{i:>2}. {r['home']:>4}ms  {r['name'][:22]}")
print("\n=== 起播最快的 10 个 ===")
for i,r in enumerate(by_play[:10],1): print(f"{i:>2}. {r['play']:>4}ms (m3u8 {r['m3u8']} + 分片 {r['seg']}) 片长{r['sec']}s  {r['name'][:20]}")
