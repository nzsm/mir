#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""alias_fix.py —— 类名别名修复
很多配置写的类名是旧写法（漏 Guard 后缀、漏 Wex 前缀、大小写不同），
包里其实有这个名字的类。按规则 + 相似度找回，产出 alias.json：缺类 -> (真类名, 包)
"""
import difflib, json, os, pickle, re, glob

ROOT = os.path.dirname(os.path.abspath(__file__))
PROXY = re.compile(r"^https?://(gh-proxy\.org|gh-proxy\.com|ghfast\.top|ghproxy\.net|ghproxy\.link)/", re.I)


def main():
    pk = pickle.load(open(os.path.join(ROOT, ".cache", "pk.pkl"), "rb"))
    own = {}          # 小写类名 -> (真类名, 包)
    for p, cs in pk.items():
        for c in cs:
            own.setdefault(c.lower(), (c, p))
    lower_all = list(own.keys())

    # 全库使用的类名里，哪些当前任何包都没有
    need = set()
    for f in glob.glob(os.path.join(ROOT, "lib", "*", "*.json")):
        try:
            cfg = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for st in cfg.get("sites") or []:
            a = PROXY.sub("", str(st.get("api") or ""), count=1).strip()
            if a.startswith("csp_"):
                need.add(a[4:])
    missing = [k for k in need if k.lower() not in own]
    print("全库用到类", len(need), "| 现有包缺", len(missing))

    MANUAL = {"woshinidie": "AowuShinidie", "ekan": "EKan", "ysso": "YiSoGuard",
              "sohaosoguard": "SoHaoSoGuard", "fishduanju": "FishDuanju"}
    alias = {}
    for k in missing:
        lk = k.lower()
        if lk in MANUAL and MANUAL[lk].lower() in own:
            alias[k] = {"cls": own[MANUAL[lk].lower()][0], "jar": own[MANUAL[lk].lower()][1], "why": "manual"}
            continue
        cands = [lk + "guard", "wex" + lk + "guard", "wex" + lk, "aowu" + lk, lk + "2"]
        hit = None
        for c in cands:
            if c in own:
                hit = (own[c][0], own[c][1], "rule:" + c); break
        if not hit:
            near = difflib.get_close_matches(lk, lower_all, n=1, cutoff=0.88)
            if near:
                hit = (own[near[0]][0], own[near[0]][1], "similar:" + near[0])
        if hit:
            alias[k] = {"cls": hit[0], "jar": hit[1], "why": hit[2]}
    print("别名命中", len(alias), "/", len(missing))
    for k, v in sorted(alias.items())[:15]:
        print("   %-22s -> %-26s %s" % (k, v["cls"], v["why"]))
    json.dump(alias, open(os.path.join(ROOT, "dist", "alias.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("已写 dist/alias.json")


if __name__ == "__main__":
    main()
