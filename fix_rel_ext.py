# -*- coding: utf-8 -*-
"""fix_rel_ext.py —— 修 ext 里的相对路径/本机路径
./lib/x.json、./pg/x.json、./ext/x、http://127.0.0.1:9978/file/TVBox/... 
统一改成仓库绝对地址，并把对应文件落到 dist/lib/。
输出到 dist/class_lib2|js_all2|py_all2|collect2 + *2 索引，避开 raw CDN 缓存。
"""
import json, os, glob, re, shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"
LIB  = os.path.join(DIST, "lib")

IDX = {}
for r, _, fs in os.walk(os.path.join(ROOT, "mirror")):
    for fn in fs:
        IDX.setdefault(fn, os.path.join(r, fn))

def put(name):
    os.makedirs(LIB, exist_ok=True)
    dst = os.path.join(LIB, name)
    if os.path.isfile(dst):
        return True
    src = IDX.get(name)
    if src and os.path.isfile(src) and os.path.getsize(src) < 400_000:
        shutil.copy(src, dst)
        return True
    return False

PAT = re.compile(r"(?:\./|http://127\.0\.0\.1:9978/file/TVBox/)(?:lib|pg|ext)/([^$#?]+)")
hit = {"fixed": 0, "miss": 0}
miss_files = {}

def fix_ext(e):
    if not isinstance(e, str) or "$" not in e and "./" not in e and "127.0.0.1" not in e:
        if not isinstance(e, str): return e
    def rep(m):
        name = os.path.basename(m.group(1))
        if put(name):
            hit["fixed"] += 1
            return "%s/dist/lib/%s" % (BASE, name)
        hit["miss"] += 1
        miss_files[name] = miss_files.get(name, 0) + 1
        return m.group(0)
    return PAT.sub(rep, e)

def run(src_dir, dst_dir):
    os.makedirs(dst_dir, exist_ok=True)
    n = 0
    for f in glob.glob(os.path.join(src_dir, "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        for s in d.get("sites", []):
            if "ext" in s:
                s["ext"] = fix_ext(s["ext"])
        json.dump(d, open(os.path.join(dst_dir, os.path.basename(f)), "w", encoding="utf-8"),
                  ensure_ascii=False, separators=(",", ":"))
        n += 1
    return n

print("class_lib", run(os.path.join(DIST, "class_lib"), os.path.join(DIST, "class_lib2")))
print("js_all",    run(os.path.join(DIST, "js_all"),    os.path.join(DIST, "js_all2")))
print("py_all",    run(os.path.join(DIST, "py_all"),    os.path.join(DIST, "py_all2")))
print("collect",   run(os.path.join(DIST, "collect"),   os.path.join(DIST, "collect2")))
print("修好 %d 处 | 缺文件 %d 处" % (hit["fixed"], hit["miss"]))
print("缺的文件：", dict(sorted(miss_files.items(), key=lambda x: -x[1])[:20]))

# 索引：把桶目录换掉
def remap(idx_name, out_name, pairs):
    d = json.load(open(os.path.join(DIST, idx_name), encoding="utf-8"))
    for u in d.get("urls", []):
        for a, b in pairs:
            u["url"] = u["url"].replace("/dist/%s/" % a, "/dist/%s/" % b)
    json.dump(d, open(os.path.join(DIST, out_name), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return len(d.get("urls", []))

print("class_index2", remap("class_index.json", "class_index2.json", [("class_lib", "class_lib2")]))
print("js_all_index2", remap("js_all_index.json", "js_all_index2.json", [("js_all", "js_all2")]))
print("py_all_index2", remap("py_all_index.json", "py_all_index2.json", [("py_all", "py_all2")]))
print("collect_ok2",  remap("collect_ok.json", "collect_ok2.json", [("collect", "collect2")]))

d = json.load(open(os.path.join(DIST, "all_index.json"), encoding="utf-8"))
for u in d.get("urls", []):
    for a, b in (("class_lib", "class_lib2"), ("js_all", "js_all2"), ("py_all", "py_all2"), ("collect", "collect2")):
        u["url"] = u["url"].replace("/dist/%s/" % a, "/dist/%s/" % b)
json.dump(d, open(os.path.join(DIST, "all_index2.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("all_index2 仓数", len(d.get("urls", [])))

t = json.load(open(os.path.join(DIST, "top_index.json"), encoding="utf-8"))
for u in t.get("urls", []):
    for a, b in (("class_lib", "class_lib2"), ("js_all", "js_all2"), ("py_all", "py_all2"), ("collect", "collect2")):
        u["url"] = u["url"].replace("/dist/%s/" % a, "/dist/%s/" % b)
json.dump(t, open(os.path.join(DIST, "top_index2.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("top_index2 仓数", len(t.get("urls", [])))
