#!/usr/bin/env python3
# 把自己写的规则（rules/*.json）生成成可直接导入播放器的独立配置（dist/<站>.json）。
# 规则内容内联进 ext，不依赖第二次请求；同时另出一份 ext 指向 URL 的版本（<站>_url.json）。
import json, os, sys, hashlib

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"
# 引擎包：本仓里已验证含 csp_XBPQ 类的包（862 类）
SPIDER = f"{BASE}/mirror/asdjkl66__TVbox/TV/jar/XBPQ.jar;md5;4145467d49e0437dc43e8bbb79e3ff7d"

DEMOS = [
    {"file": "zxzjhd.json", "key": "zxzjhd", "name": "在线之家", "rule_url": f"{BASE}/rules/zxzjhd.json"},
    {"file": "au325.json", "key": "au325", "name": "奥特影视", "rule_url": f"{BASE}/rules/au325.json"},
]


def build(rule_file, key, name, rule_url):
    rule = json.load(open(os.path.join(ROOT, "rules", rule_file), encoding="utf-8"))
    site = {"key": key, "name": name, "type": 3, "api": "csp_XBPQ",
            "searchable": 1, "quickSearch": 1, "filterable": 0,
            "ext": json.dumps(rule, ensure_ascii=False, separators=(",", ":"))}
    inline = {"spider": SPIDER, "sites": [site]}
    json.dump(inline, open(os.path.join(ROOT, "dist", key + ".json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    site2 = dict(site); site2["ext"] = rule_url
    json.dump({"spider": SPIDER, "sites": [site2]},
              open(os.path.join(ROOT, "dist", key + "_url.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"{key}: 内联 {len(site['ext'])} 字节 → dist/{key}.json；外链版 → dist/{key}_url.json")


def build_all():
    """把全部重写站合成一个入口配置：播放器只填这一个地址就能拿到所有站。"""
    sites = []
    for d in DEMOS:
        rule = json.load(open(os.path.join(ROOT, "rules", d["file"]), encoding="utf-8"))
        sites.append({"key": d["key"], "name": d["name"], "type": 3, "api": "csp_XBPQ",
                      "searchable": 1, "quickSearch": 1, "filterable": 0,
                      "ext": json.dumps(rule, ensure_ascii=False, separators=(",", ":"))})
    json.dump({"spider": SPIDER, "sites": sites},
              open(os.path.join(ROOT, "dist", "gwr.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"合并入口：{len(sites)} 站 → dist/gwr.json")


if __name__ == "__main__":
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    for d in DEMOS:
        build(d["file"], d["key"], d["name"], d["rule_url"])
    build_all()
