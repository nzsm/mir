#!/usr/bin/env python3
# 从 GitHub Actions（美国出口）探这些域名，用来判断“本机不通”是站关了还是地域/IP 被拦。
import json, socket, sys, urllib.request, urllib.error
HOSTS = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "probe_hosts.json", encoding="utf-8"))
PATHS = ["", "/api.php/provide/vod/?ac=list", "/index.php/ajax/data?mid=1&tid=1&limit=2"]
UA = {"user-agent": "Mozilla/5.0 (Linux; Android 13; Pixel 6)"}
def one(h):
    r = {"dns": ""}
    try:
        r["dns"] = ",".join(sorted({x[4][0] for x in socket.getaddrinfo(h, 443, type=socket.SOCK_STREAM)})[:2])
    except Exception as e:
        r["dns"] = "fail:" + type(e).__name__
    for p in PATHS:
        u = "https://" + h + p
        try:
            resp = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=15)
            body = resp.read(200).decode("utf-8", "replace").strip()
            r[p or "/"] = {"code": resp.status, "head": body[:60],
                           "json": body.startswith("{") and '"list"' in body}
        except urllib.error.HTTPError as e:
            r[p or "/"] = {"code": e.code, "loc": str(e.headers.get("Location") or "")[:80]}
        except Exception as e:
            r[p or "/"] = {"err": type(e).__name__}
    return r
out = {h: one(h) for h in HOSTS}
json.dump({"where": "github-actions", "result": out}, open("dist/probe.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False)[:800])
