#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""域名体检：把全库站点域名探一遍活，产出 dist/domain_alive.json
死链（DNS 不通 / 超时 / 5xx）的站不删，标记出来，交给 merge 决定是否从默认列表摘掉。
"""
import concurrent.futures as cf
import json
import os
import ssl
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
UA = ("Mozilla/5.0 (Linux; Android 10; SM-G981B) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36")
SKIP = ("github.com", "githubusercontent.com", "gh-proxy", "ghfast", "moeyy",
        "gcdn.mirr", "127.0.0.1", "localhost", "workers.dev", "vercel.app",
        "netlify.app", "gitlab", "gitee.com", "jsdelivr", "unpkg.com",
        "agit.ai", "catbox.n13.club", "goorm.io", "cdn.jsdelivr")
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def host_of(st):
    ext = st.get("ext")
    api = str(st.get("api", ""))
    u = ""
    if isinstance(ext, str):
        e = ext.strip()
        if e.startswith("http"):
            u = e
        elif e.startswith("//"):
            u = "https:" + e
        elif e.startswith("{"):
            try:
                d = json.loads(e)
                for k in ("主页url", "url", "homeUrl", "host"):
                    if isinstance(d.get(k), str) and d[k].startswith("http"):
                        u = d[k]
                        break
            except Exception:
                pass
    if not u and api.startswith("http"):
        u = api
    if not u:
        return ""
    return (urllib.parse.urlparse(u).netloc or "").lower()


def probe(host):
    for scheme in ("https://", "http://"):
        try:
            req = urllib.request.Request(scheme + host + "/",
                                         headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=8, context=CTX) as r:
                return host, str(r.status), len(r.read(2048))
        except Exception as e:
            code = getattr(e, "code", None)
            if code:
                return host, str(code), 0
    return host, "000", 0


def main():
    hosts = set()
    import glob
    for f in glob.glob(os.path.join(ROOT, "lib", "*", "*.json")):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for st in d.get("sites", []):
            h = host_of(st)
            if h and not any(s in h for s in SKIP):
                hosts.add(h)
    hosts = sorted(hosts)
    print(f"待探域名 {len(hosts)} 个")
    res = {}
    with cf.ThreadPoolExecutor(50) as ex:
        for i, (h, code, size) in enumerate(ex.map(probe, hosts), 1):
            res[h] = {"code": code, "size": size}
            if i % 100 == 0:
                print(f"  {i}/{len(hosts)}")
    alive = [h for h, v in res.items() if v["code"] in ("200", "301", "302", "304", "401", "404")]
    dead = [h for h, v in res.items() if h not in alive]
    print(f"活 {len(alive)} / 死 {len(dead)}")
    json.dump({"alive": sorted(alive), "dead": sorted(dead), "detail": res},
              open(os.path.join(ROOT, "dist", "domain_alive.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=0)
    print("写出 dist/domain_alive.json")


if __name__ == "__main__":
    main()
