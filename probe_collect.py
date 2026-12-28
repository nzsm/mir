#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""probe_collect.py —— 把全库"采集型站点"(苹果CMS，type 0/1)批量实测，挑出真能出数据的

为什么先做这一批：
  这类站不依赖任何 jar / JS / Python 运行时，播放器直接 HTTP 就能出列表，
  是现役 NZ 上唯一"不用改播放器就能跑"的大头（全库 5152 个）。

判定：
  请求 api 原地址（多数支持 ?ac=list），返回 200 且含 vod_/class/JSON 列表即算活。
  ？超时、403、429 不判死，只记 retry（下轮再测）。

输出：
  dist/collect_ok.json      实测有数据的站（按仓分组，单仓上限 300）
  dist/collect_status.json  每个站的体检结果
"""
import concurrent.futures as cf
import glob
import json
import os
import re
import ssl
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "dist")
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"
UA = ("Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36")
PROXY = re.compile(r"^https?://(gh-proxy\.org|gh-proxy\.com|ghfast\.top|ghproxy\.net|ghproxy\.link)/", re.I)
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def norm_api(a):
    a = PROXY.sub("", a or "", count=1).strip()
    return a.split(";md5;")[0].strip()


def is_collect(st):
    api = norm_api(str(st.get("api") or ""))
    if not api.startswith("http"):
        return None
    low = api.lower()
    if low.endswith((".py", ".js")):
        return None
    if "api.php" in low or "provide/vod" in low or "ac=" in low:
        return api
    t = str(st.get("type"))
    if t in ("0", "1") and ("json" in low or "/api" in low or low.endswith("/")):
        return api
    return None


def fetch(url, timeout=8):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        return r.status, r.read(60000)


def probe(api):
    """返回 (状态, 提示)"""
    sep = "&" if "?" in api else "?"
    tries = [api + sep + "ac=list"] + ([api] if "?" in api else [])
    for u in tries:
        try:
            code, body = fetch(u)
        except Exception as e:
            msg = str(e)[:40]
            if "timed out" in msg or "timeout" in msg.lower():
                return "retry", "timeout"
            if "403" in msg:
                return "retry", "403"
            if "429" in msg:
                return "retry", "429"
            return "dead", msg
        if code != 200:
            return "retry", "http%d" % code
        txt = body.decode("utf-8", "ignore")
        if '"vod_' in txt or "'vod_" in txt or "<video>" in txt or '"class"' in txt or "<list" in txt:
            return "ok", "%dB" % len(body)
        if len(txt.strip()) < 30:
            return "dead", "空返回"
    return "dead", "无数据"


def main():
    sites = []
    for f in glob.glob(os.path.join(ROOT, "lib", "*", "*.json")):
        repo = os.path.basename(os.path.dirname(f))
        try:
            cfg = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for st in cfg.get("sites") or []:
            if not isinstance(st, dict) or not st.get("key"):
                continue
            api = is_collect(st)
            if not api:
                continue
            it = dict(st)
            it["api"] = api
            sites.append((repo, it))

    # 同一 api 只探一次
    uniq, seen = [], set()
    for repo, st in sites:
        k = st["api"]
        if k in seen:
            continue
        seen.add(k)
        uniq.append((repo, st))
    print("采集型站点", len(sites), "| 唯一接口", len(uniq))

    results = {}
    with cf.ThreadPoolExecutor(max_workers=24) as ex:
        futs = {ex.submit(probe, st["api"]): (repo, st) for repo, st in uniq}
        for i, fu in enumerate(cf.as_completed(futs), 1):
            repo, st = futs[fu]
            try:
                status, note = fu.result()
            except Exception as e:
                status, note = "dead", str(e)[:40]
            results[st["api"]] = (status, note)
            if i % 200 == 0:
                print("  已测", i)

    ok, stat = [], {"ok": 0, "dead": 0, "retry": 0}
    for repo, st in sites:
        status, note = results.get(st["api"], ("retry", "未测"))
        stat[status] = stat.get(status, 0) + 1
        if status == "ok":
            it = dict(st)
            it["_repo"] = repo
            ok.append(it)
    print("结果：", stat, "| 可用站", len(ok))

    # 按仓分组，单仓上限 300
    by = {}
    for st in ok:
        by.setdefault(st["_repo"], []).append(st)
    os.makedirs(os.path.join(OUT, "collect"), exist_ok=True)
    rows = []
    for repo, lst in sorted(by.items(), key=lambda x: -len(x[1])):
        for i in range(0, len(lst), 300):
            ch = lst[i:i + 300]
            slug = re.sub(r"[^a-zA-Z0-9]+", "_", repo)[:30]
            part = slug if len(lst) <= 300 else "%s_%d" % (slug, i // 300 + 1)
            for s in ch:
                s.pop("_repo", None)
            json.dump({"spider": "", "sites": ch},
                      open(os.path.join(OUT, "collect", part + ".json"), "w", encoding="utf-8"),
                      ensure_ascii=False, separators=(",", ":"))
            rows.append((repo, part, len(ch)))
            print("  产出 %-34s %3d 站" % (part, len(ch)))

    json.dump({"urls": [{"name": "%s·采集可用（%d站）" % (r[0][:12], r[2]),
                         "url": "%s/dist/collect/%s.json" % (BASE, r[1])} for r in rows]},
              open(os.path.join(OUT, "collect_ok.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump({k: {"s": v[0], "n": v[1]} for k, v in results.items()},
              open(os.path.join(OUT, "collect_status.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=0)
    print("仓数", len(rows))


if __name__ == "__main__":
    main()
