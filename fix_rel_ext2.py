# -*- coding: utf-8 -*-
"""fix_rel_ext2.py —— 第二轮：本机路径 + 任意相对目录
覆盖 http://127.0.0.1:9978/file/xxx/yyy.json 与 ./xxx/yyy.txt 等全部形态。
输出 class_lib3 / js_all3 / py_all3 / collect3 + *3 索引。
"""
import json, os, glob, re, shutil
from collections import Counter

ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"
LIB = os.path.join(DIST, "lib")

IDX = {}
for r, _, fs in os.walk(os.path.join(ROOT, "mirror")):
    for fn in fs: IDX.setdefault(fn, os.path.join(r, fn))

def put(name):
    os.makedirs(LIB, exist_ok=True)
    dst = os.path.join(LIB, name)
    if os.path.isfile(dst): return True
    src = IDX.get(name)
    if src and os.path.getsize(src) < 400_000:
        shutil.copy(src, dst); return True
    return False

# 只处理 .json/.txt/.js 结尾的文件引用；前面必须是相对路径或本机路径
PAT = re.compile(r"(?:\./|http://127\.0\.0\.1:9978/[^$]*?/)([^$#?'\"\s+]+?\.(?:json|txt|js))")
hit = Counter(); miss = Counter()

def fix_ext(e):
    if not isinstance(e, str): return e
    def rep(m):
        raw = m.group(1)
        name = os.path.basename(raw)
        if put(name):
            hit[name] += 1
            return "%s/dist/lib/%s" % (BASE, name)
        miss[name] += 1
        return m.group(0)
    return PAT.sub(rep, e)

def run(src, dst):
    os.makedirs(dst, exist_ok=True); n = 0
    for f in glob.glob(os.path.join(src, "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        for s in d.get("sites", []):
            if "ext" in s: s["ext"] = fix_ext(s["ext"])
        json.dump(d, open(os.path.join(dst, os.path.basename(f)), "w", encoding="utf-8"),
                  ensure_ascii=False, separators=(",", ":")); n += 1
    return n

print("class_lib3", run(os.path.join(DIST, "class_lib2"), os.path.join(DIST, "class_lib3")))
print("js_all3",    run(os.path.join(DIST, "js_all2"),    os.path.join(DIST, "js_all3")))
print("py_all3",    run(os.path.join(DIST, "py_all2"),    os.path.join(DIST, "py_all3")))
print("collect3",   run(os.path.join(DIST, "collect2"),   os.path.join(DIST, "collect3")))
print("修好", sum(hit.values()), "处 | 缺文件", sum(miss.values()), "处")
print("缺的最多:", miss.most_common(12))

def remap(idx, out, a, b):
    d = json.load(open(os.path.join(DIST, idx), encoding="utf-8"))
    for u in d.get("urls", []): u["url"] = u["url"].replace("/dist/%s/" % a, "/dist/%s/" % b)
    json.dump(d, open(os.path.join(DIST, out), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return len(d.get("urls", []))

print("class_index3", remap("class_index2.json", "class_index3.json", "class_lib2", "class_lib3"))
print("js_all_index3", remap("js_all_index2.json", "js_all_index3.json", "js_all2", "js_all3"))
print("py_all_index3", remap("py_all_index2.json", "py_all_index3.json", "py_all2", "py_all3"))
print("collect_ok3",  remap("collect_ok2.json", "collect_ok3.json", "collect2", "collect3"))

for src, out, pairs in (("all_index2.json", "all_index3.json", None), ("top_index2.json", "top_index3.json", None)):
    d = json.load(open(os.path.join(DIST, src), encoding="utf-8"))
    for u in d.get("urls", []):
        for a, b in (("class_lib2", "class_lib3"), ("js_all2", "js_all3"), ("py_all2", "py_all3"), ("collect2", "collect3")):
            u["url"] = u["url"].replace("/dist/%s/" % a, "/dist/%s/" % b)
    json.dump(d, open(os.path.join(DIST, out), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(out, len(d.get("urls", [])), "仓")
