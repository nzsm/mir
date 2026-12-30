# -*- coding: utf-8 -*-
"""uidkey.py —— 站点 key 全局唯一化
多仓合并后 TVBox 按 key 索引站点，key 撞车会导致「名称/封面/播放三者不一致」。
只改 key，不动 name、api、ext、spider。
输出 dist/uid_lib/*（全量）与 dist/good_uid_lib/*（能开优先）+ 两个新索引。
"""
import json, os, glob, re

ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"

def resolve(url):
    """索引里的 url → 本地文件"""
    p = url.split("/dist/", 1)[-1]
    return os.path.join(DIST, p)

def process(index_name, out_dir_name, out_index_name, prefix):
    idx = json.load(open(os.path.join(DIST, index_name), encoding="utf-8"))
    out_dir = os.path.join(DIST, out_dir_name); os.makedirs(out_dir, exist_ok=True)
    used = set(); urls = []; clash_in_repo = 0
    for i, u in enumerate(idx["urls"], 1):
        p = resolve(u["url"])
        if not os.path.isfile(p):
            print("  跳过（本地没有）", u["name"]); continue
        d = json.load(open(p, encoding="utf-8"))
        sites = d.get("sites", [])
        seen_in = {}
        for s in sites:
            old = str(s.get("key") or "")
            base = "%s%03d_%s" % (prefix, i, old)
            k = base
            if k in seen_in:
                seen_in[k] += 1; k = "%s_%d" % (base, seen_in[k]); clash_in_repo += 1
            else:
                seen_in[k] = 1
            # 全局兜底去重
            while k in used:
                clash_in_repo += 1; k = k + "x"
            used.add(k)
            s["key"] = k
        fn = os.path.basename(p)
        json.dump({"spider": d.get("spider", ""), "sites": sites},
                  open(os.path.join(out_dir, fn), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        urls.append({"name": u["name"], "url": "%s/dist/%s/%s" % (BASE, out_dir_name, fn)})
    json.dump({"urls": urls}, open(os.path.join(DIST, out_index_name), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("  %s → %d 仓，唯一 key %d 个，仓内撞车处理 %d 次" % (out_index_name, len(urls), len(used), clash_in_repo))

print("全量：")
process("all_index3.json", "uid_lib", "uid_index.json", "c")
print("能开优先：")
process("good_index2.json", "good_uid_lib", "good_uid_index.json", "g")
