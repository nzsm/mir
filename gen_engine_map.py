#!/usr/bin/env python3
# 生成 dist/engine_map.json：站点 api 类 → 本地引擎包（jar/bin）对照，以及每份配置的“类命中率”。
# 只读 mirror/fixed，不改任何配置；用来判断“一个 jar 能不能带全部站”以及“哪些站缺类”。
import json, os, glob, zipfile, struct, collections
ROOT = os.path.dirname(os.path.abspath(__file__))

def _uleb(b, o):
    v = s = 0
    while o < len(b):
        x = b[o]; o += 1; v |= (x & 0x7f) << s
        if x < 0x80: break
        s += 7
    return v, o

def dex_classes(b):
    if len(b) < 0x70 or b[:4] != b"dex\n": return set()
    try:
        s_size, s_off = struct.unpack_from("<II", b, 0x38)
        t_size, t_off = struct.unpack_from("<II", b, 0x40)
        cd_size, cd_off = struct.unpack_from("<II", b, 0x60)
        types = [struct.unpack_from("<I", b, t_off + 4 * i)[0] for i in range(min(t_size, (len(b) - t_off) // 4))]
        out = set()
        for i in range(min(cd_size, (len(b) - cd_off) // 32)):
            ci = struct.unpack_from("<I", b, cd_off + 32 * i)[0]
            if ci >= len(types): continue
            si = types[ci]
            if si >= s_size: continue
            so = struct.unpack_from("<I", b, s_off + 4 * si)[0]
            _, st = _uleb(b, so); end = b.find(b"\0", st)
            if end < 0: continue
            s = b[st:end].decode("utf-8", "replace")
            if s.startswith("L") and s.endswith(";"): s = s[1:-1]
            out.add(s.replace("/", "."))
        return out
    except Exception:
        return set()

def load_jar(path):
    got = set()
    try:
        z = zipfile.ZipFile(path)
        for n in z.namelist():
            if n.endswith(".dex"): got |= dex_classes(z.read(n))
    except Exception:
        return set()
    return got

def api_to_class(a):
    a = (a or "").strip()
    if a.startswith("csp_"): return "com.github.catvod.spider." + a[4:]
    return a

def main():
    jars = [p for p in glob.glob(os.path.join(ROOT, "mirror/**/*.jar"), recursive=True)
            + glob.glob(os.path.join(ROOT, "mirror/_engines/*"), recursive=True)
            if os.path.isfile(p) and os.path.getsize(p) > 0]
    jcls = {}
    for p in jars:
        c = load_jar(p)
        if c: jcls[os.path.relpath(p, ROOT)] = c
    allcls = collections.defaultdict(list)
    for rel, cs in jcls.items():
        for c in cs: allcls[c].append(rel)

    cfg_hit = collections.Counter(); cfg_all = collections.Counter()
    class_sites = collections.Counter()
    missing = collections.Counter()
    for p in glob.glob(os.path.join(ROOT, "fixed/*/**/*.json"), recursive=True):
        try: j = json.load(open(p, encoding="utf-8", errors="ignore"))
        except Exception: continue
        if not isinstance(j, dict): continue
        repo = os.path.relpath(p, os.path.join(ROOT, "fixed")).split(os.sep)[0]
        sp = j.get("spider")
        sp_rel = None
        if isinstance(sp, str) and sp.startswith("https://raw.githubusercontent.com/nzsm/mir/main/"):
            sp_rel = sp.split("/main/", 1)[1]
        have = jcls.get(sp_rel, set()) if sp_rel else set()
        for s in (j.get("sites") or []):
            if not isinstance(s, dict): continue
            a = s.get("api")
            if not isinstance(a, str) or not (a.startswith("csp_") or a.startswith("com.")): continue
            cl = api_to_class(a); class_sites[cl] += 1
            cfg_all[repo] += 1
            if cl in have: cfg_hit[repo] += 1
            elif cl in allcls: pass          # 本仓别的 jar 里有
            else: missing[cl] += 1

    out = {
        "note": "站点 api 类 → 本地引擎包对照；class 命中本配置自带 spider 的才计 hit。只读产物，不改配置。",
        "engines": {rel: {"classes": len(cs)} for rel, cs in sorted(jcls.items())},
        "class_index": {c: {"sites": class_sites.get(c, 0), "jars": jars[:8], "jars_total": len(jars)}
                        for c, jars in sorted(allcls.items(), key=lambda x: -class_sites.get(x[0], 0))[:1500]},
        "missing": [{"api": c, "sites": n} for c, n in missing.most_common()],
        "per_repo": {r: {"sites": cfg_all[r], "hit_in_own_spider": cfg_hit[r],
                         "rate": round(cfg_hit[r] * 100.0 / cfg_all[r], 1) if cfg_all[r] else 0}
                     for r in sorted(cfg_all)},
    }
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    with open(os.path.join(ROOT, "dist/engine_map.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("引擎包(能解析出类):", len(jcls), " 类总数:", len(allcls))
    for r, v in out["per_repo"].items():
        print(f"  {r:28} 站 {v['sites']:5}  自带jar能供 {v['hit_in_own_spider']:5}  {v['rate']}%")
    print("彻底缺类:", len(missing), "涉及站:", sum(missing.values()))

if __name__ == "__main__":
    main()
