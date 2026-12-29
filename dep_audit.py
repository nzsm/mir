#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dep_audit.py —— 按新抓取规则审计"配置引用了但镜像里没有"的文件
mirror.mjs 以前只认 .js/.jar/.py/.json，伪装成 .png/.jpg/.bin 的引擎全被漏掉。
这里复现新规则（只排除文档/图标后缀），列出缺什么，--fix 时直接补抓。
"""
import glob, json, os, posixpath, re, sys, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
MIRROR = os.path.join(ROOT, "mirror")
RAW = "https://raw.githubusercontent.com"
FIELD_RE = re.compile(r'"(spider|ext|jar|js|api)"\s*:\s*"([^"]{1,400})"', re.I)
BAD_EXT = re.compile(r"\.(md|markdown|yml|yaml|html|htm|css|map|svg|woff2?|ttf|otf|ico|gif)$", re.I)


def split_ref(v):
    for sep in (";", "$$$"):
        i = v.find(sep)
        if i >= 0:
            return v[:i]
    return v


def main():
    fix = "--fix" in sys.argv
    # 上游仓名：从 upstream.json 拿 repo -> branch
    branch = {}
    try:
        up = json.load(open(os.path.join(ROOT, "upstream.json"), encoding="utf-8"))
        for r in up.get("repos") or []:
            b = r.get("branch") or "main"
            branch[r["repo"]] = b
    except Exception as e:
        print("读 upstream.json 失败:", e)

    miss = []
    for f in glob.glob(os.path.join(MIRROR, "*", "**", "*.json"), recursive=True):
        rel = os.path.relpath(f, MIRROR).replace(os.sep, "/")
        parts = rel.split("/", 1)
        if len(parts) < 2:
            continue
        repo = parts[0].replace("__", "/", 1)
        cfgrel = parts[1]
        try:
            text = open(f, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        if '"spider"' not in text and '"ext"' not in text:
            continue
        for m in FIELD_RE.finditer(text):
            head = split_ref(m.group(2)).strip()
            if not head or "://" in head or "?" in head:
                continue
            if not re.search(r"\.[a-z0-9]{1,8}$", head, re.I):
                continue
            if BAD_EXT.search(head):
                continue
            tgt = posixpath.normpath(posixpath.join(posixpath.dirname(cfgrel), head.lstrip("./")))
            local = os.path.join(MIRROR, parts[0], tgt)
            if os.path.exists(local):
                continue
            miss.append({"repo": repo, "cfg": cfgrel, "field": m.group(1).lower(),
                         "head": head, "tgt": tgt, "branch": branch.get(repo, "main")})
    print("配置引用了但镜像里缺失：", len(miss))
    byext = {}
    for x in miss:
        e = os.path.splitext(x["head"])[1].lower()
        byext[e] = byext.get(e, 0) + 1
    print("按后缀：", dict(sorted(byext.items(), key=lambda kv: -kv[1])))
    json.dump(miss, open(os.path.join(ROOT, "dist", "dep_missing.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    if not fix:
        for x in miss[:12]:
            print("   %-6s %-40s %s" % (x["field"], x["repo"], x["head"][:50]))
        print("加 --fix 补抓")
        return

    ok = fail = 0
    for x in miss:
        url = "%s/%s/%s/%s" % (RAW, x["repo"], x["branch"], x["tgt"])
        dst = os.path.join(MIRROR, x["repo"].replace("/", "__"), x["tgt"])
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                buf = r.read(12 * 1024 * 1024)
            if not buf:
                fail += 1
                continue
            iszip = buf[:4] == b"PK\x03\x04"
            texty = sum(1 for b in buf[:4096] if b in (9, 10, 13) or 32 <= b <= 126 or b >= 0xC0) / max(1, len(buf[:4096])) > 0.9
            if not iszip and not texty:
                fail += 1
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            open(dst, "wb").write(buf)
            ok += 1
            print("  ✓ %-42s %s %dKB" % (x["repo"], x["head"][:34], len(buf) // 1024))
        except Exception as e:
            fail += 1
    print("补抓完成：成功", ok, "失败", fail)


if __name__ == "__main__":
    main()
