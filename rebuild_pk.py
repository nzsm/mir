#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rebuild_pk.py —— 重扫全库所有引擎包，提取其中的 spider 类名
产出 /tmp/pk.pkl：{包相对路径: [类名...]}
只按 dex 里的类描述符字符串提取，不执行、不改包。
"""
import glob, os, pickle, re, zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
PAT = re.compile(rb"Lcom/github/catvod/spider/([A-Za-z0-9_$]+);")

def main():
    pk = {}
    files = []
    # 不限扩展名：很多配置把 jar 伪装成 .png/.jpg/.bin 绕过 raw 限制，只能按文件头判断
    for pat in ("mirror/**/*", "jar/*"):
        files += glob.glob(os.path.join(ROOT, pat), recursive=True)
    files = sorted(set(files))
    print("候选包", len(files))
    for f in files:
        try:
            if not os.path.isfile(f) or os.path.getsize(f) < 3000:
                continue
            with open(f, "rb") as fh:
                if fh.read(4) != b"PK\x03\x04":
                    continue
            zf = zipfile.ZipFile(f)
        except Exception:
            continue
        cls = set()
        for n in zf.namelist():
            if not (n.startswith("classes") and n.endswith(".dex")):
                continue
            try:
                data = zf.read(n)
            except Exception:
                continue
            for m in PAT.findall(data):
                c = m.decode("utf-8", "ignore").split("$")[0]
                if c:
                    cls.add(c)
        zf.close()
        if cls:
            rel = os.path.relpath(f, ROOT).replace(os.sep, "/")
            pk[rel] = sorted(cls)
    os.makedirs(os.path.join(ROOT, ".cache"), exist_ok=True)
    pickle.dump(pk, open(os.path.join(ROOT, ".cache", "pk.pkl"), "wb"))
    print("有效包", len(pk), "| 类并集", len(set().union(*pk.values())) if pk else 0)
    top = sorted(pk.items(), key=lambda kv: -len(kv[1]))[:5]
    for k, v in top:
        print("  %4d类  %s" % (len(v), k))

if __name__ == "__main__":
    main()
