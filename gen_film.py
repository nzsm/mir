# -*- coding: utf-8 -*-
"""
从 mirror/ 里所有上游单仓配置生成自己的影视/网盘多仓入口。

规则（不删站、不改 api）：
1. 只读上游 sites 列表，api/name/ext 原样搬，不做任何改写；
2. 剔除的只有"没有 api 的空壳"：分隔符占位 --- N ---、提示站（📢…）、api 为空的；
3. type 若写成字符串（"3"）转成数字；type 为 -1/None 的置 3；
4. key 全局唯一化，撞车用 z<md5> 兜底；
5. 影视与网盘分开：站名/api 命中网盘磁力关键词的进网盘入口；
6. 影视按 (上游仓, 配置文件) 分仓，单仓 >=150 站独立成仓，<150 合并成"综合合集"；
   带加固壳引擎包的仓排最后并加"带壳 · "前缀；
7. parse 规则：采集站(type 0/1) 首集默认直连 parse=0；
   若 api 明显指向正版站解析（youku/iqiyi/qq/mgtv 等关键字）则 parse=1；
   类名站(type 3) 一律不写 parse，交给引擎决定；
8. 只增不删：把上一次生成的站并进来，上一版里这一版没有的站，放进"历史保留"仓，
   一个都不丢。
"""
import json, os, glob, re, hashlib, urllib.parse, unicodedata
from collections import Counter, OrderedDict

ROOT = os.path.dirname(os.path.abspath(__file__))
MIRROR = os.path.join(ROOT, 'mirror')
DIST = os.path.join(ROOT, 'dist')
LIB = os.path.join(DIST, 'new_lib')
RAW = 'https://raw.githubusercontent.com/nzsm/mir/main/dist/new_lib/'

SHELL_JARS = {
    'spider.jar', 'fish-1151215.jar', 'myer.jar', 'Yoursmile.jar',
    'fty.jar', 'pro.jar', 'yt.jar',
}
NETDISK_KW = (
    '网盘', '玩偶', '夸克', '阿里', '百度网盘', '115', '天翼', 'UC', '迅雷',
    'pikpak', '磁力', 'AList', 'alist', '云盘', '盘搜', '网盘搜索',
)
VIP_KW = ('youku.com', 'iqiyi.com', 'v.qq.com', 'mgtv.com', 'bilibili.com',
          'sohu.com', 'le.com', 'tudou.com', 'pptv', '咪咕', '芒果')


def stable_key(name, api, idx):
    h = hashlib.md5(('%s|%s' % (name, api)).encode('utf-8')).hexdigest()[:9]
    return 'z' + h


def norm_api(api):
    """去掉 api 里自带的 ac= 参数。
    原因：播放器搜索是硬拼 ?ac=detail&wd=，若 api 已带 ?ac=list 会变成
    ?ac=list?ac=detail&wd= 参数错乱，搜索整条废掉且返回不带图。
    只剥 ac 参数，其他参数（type/at/xml 等）原样保留。
    """
    if not api or not isinstance(api, str):
        return api
    a, sep, q = api.partition('?')
    if not sep or not q:
        return api
    keep = [p for p in q.split('&') if p and not re.match(r'^ac\s*=', p)]
    out = a + ('?' + '&'.join(keep) if keep else '')
    return out.rstrip('?')


RAW_JAR = 'https://raw.githubusercontent.com/nzsm/mir/main/dist/jars/'
JAR_DIR = os.path.join(DIST, 'jars')


def norm_name(n):
    """站名归一化：去 emoji 变体选择符、统一全半角、去首尾空白。
    老库和新库同一站的名字常差一个 VS16(U+FE0F)，直接比字符串会误判成两个站。
    """
    s = unicodedata.normalize('NFKC', str(n or ''))
    return s.replace('\ufe0f', '').replace('\u200d', '').strip()


def jar_basename(v):
    b = str(v).split(';')[0].split('?')[0]
    try:
        b = urllib.parse.unquote(b)
    except Exception:
        pass
    return os.path.basename(b)


def fix_jar(v):
    """把相对路径引擎改成线上绝对地址。
    上游写的是 ./jar/x.jar、./lib/x.jar 这种相对它自己仓根目录的路径，
    站搬过来以后这些文件不在新位置，播放器 404 就报 jar load err。
    处理：改写成 dist/jars/ 下的绝对地址；本地没有这个文件的返回 None，
    由调用方删掉该字段（少一个自定义引擎，也不要挂必然 404 的地址）。
    同时去掉 md5 校验段，避免同名不同版本导致校验失败。
    """
    if not v:
        return None
    s = str(v)
    if s.startswith('http'):
        return s
    b = jar_basename(s)
    if not b or not os.path.exists(os.path.join(JAR_DIR, b)):
        return None
    return RAW_JAR + b


def is_placeholder(site):
    name = str(site.get('name') or '')
    api = site.get('api')
    if api is None or str(api).strip() == '':
        return True
    if re.match(r'^-{2,}\s*\d+\s*-{2,}$', name.strip()):
        return True
    if name.startswith('📢') or '先配置' in name:
        return True
    return False


def fix_type(site):
    t = site.get('type')
    if isinstance(t, str):
        try:
            site['type'] = int(t)
        except Exception:
            site['type'] = 3
    elif t in (-1, None):
        site['type'] = 3
    return site


def fix_parse(site):
    t = site.get('type')
    api = str(site.get('api') or '').lower()
    if t in (0, 1):
        site['parse'] = 1 if any(k in api for k in VIP_KW) else 0
    else:
        site.pop('parse', None)
    return site


def clean_name(n):
    n = re.sub(r'（\d+站）', '', str(n or '')).strip()
    n = n.replace('带壳 ', '').replace('·带壳', '')
    return re.sub(r'^\d+\s+', '', n)


def tag(n, m):
    return '%s（%d站）' % (n, m)


def load_upstream():
    """返回 [(owner, cfg_rel, repo_obj)]"""
    repos = []
    pats = ['*/*.json', '*/*/*.json', '*/*/*/*.json', '*/*/*/*/*.json']
    seen = set()
    for pat in pats:
        for p in glob.glob(os.path.join(MIRROR, pat)):
            rel = p[len(MIRROR) + 1:]
            if rel in seen:
                continue
            seen.add(rel)
            owner = rel.split('/')[0]
            try:
                o = json.load(open(p, encoding='utf-8'))
            except Exception:
                continue
            if isinstance(o, dict) and isinstance(o.get('sites'), list) and o['sites']:
                repos.append((owner, rel, o))
    return repos


def load_previous():
    """上一次生成的站 + 历史库，用于只增不删。按 (name, api) 记，不用 key（key 每轮会重算）
    除当前 new_lib 外，还要把老的 film_lib（film_index7 时代的库）一起读进来，
    这样上游镜像仓从 60 多个收缩到 14 个以后，老库里独有的站不会凭空消失。
    """
    prev = {}
    pats = [os.path.join(LIB, 'f*.json'), os.path.join(DIST, 'film_lib', '*.json')]
    for pat in pats:
      for f in sorted(glob.glob(pat)):
        try:
            o = json.load(open(f, encoding='utf-8'))
        except Exception:
            continue
        for s in o.get('sites') or []:
            s2 = dict(s)
            s2['api'] = norm_api(s2.get('api'))
            prev[(str(s2.get('name')), str(s2.get('api')))] = s2
    return prev


def build():
    repos = load_upstream()
    # 1) 全量收集 + 剔除占位
    rows = []
    for owner, rel, o in repos:
        cfg = os.path.basename(rel).replace('.json', '')
        spider = o.get('spider')
        for s in o['sites']:
            if is_placeholder(s):
                continue
            s = fix_type(dict(s))
            s['api'] = norm_api(s.get('api'))
            if 'jar' in s:
                fj = fix_jar(s.get('jar'))
                if fj:
                    s['jar'] = fj
                else:
                    s.pop('jar', None)
            rows.append({'owner': owner, 'cfg': cfg, 'spider': spider, 'site': s})
    # 2) 全局去重（name, api）
    uniq = OrderedDict()
    for r in rows:
        s = r['site']
        k = (str(s.get('name')), str(s.get('api')))
        if k not in uniq:
            uniq[k] = r
    # 3) key 唯一化
    used = set()
    for r in uniq.values():
        s = r['site']
        k = str(s.get('key') or '').strip()
        if not k or k in used:
            k = stable_key(s.get('name'), s.get('api'), 0)
            n = 1
            while k in used:
                k = stable_key(s.get('name'), s.get('api'), n)
                n += 1
            s['key'] = k
        used.add(k)
        fix_parse(s)
    # 4) 影视 / 网盘 分流
    film, nd = [], []
    for r in uniq.values():
        s = r['site']
        blob = str(s.get('name') or '') + ' ' + str(s.get('api') or '')
        (nd if any(k in blob for k in NETDISK_KW) else film).append(r)
    # 5) 只增不删：补入上版有、这版没有的站
    prev = load_previous()
    now_keys = set((str(r['site'].get('name')), str(r['site'].get('api'))) for r in film + nd)
    now_norm = set((norm_name(r['site'].get('name')), str(r['site'].get('api'))) for r in film + nd)
    carry = []
    for k, s in prev.items():
        if k in now_keys:
            continue
        # 再按归一化名称比一次：老库里的站名可能带/不带 emoji 变体符(VS16)，
        # 直接比字符串会把同一站当成两个，落库后 key 冲突
        if (norm_name(s.get('name')), str(s.get('api'))) in now_norm:
            continue
        s = dict(s)
        if 'jar' in s:
            fj = fix_jar(s.get('jar'))
            if fj:
                s['jar'] = fj
            else:
                s.pop('jar', None)
        ck = str(s.get('key') or '').strip()
        if ck and ck in used:
            # key 撞了不等于同一站（老库里不同站用过同名 key），重算一个新 key 而不是丢掉这个站
            ck = ''
        if not ck:
            ck = stable_key(s.get('name'), s.get('api'), 0)
            n = 1
            while ck in used:
                ck = stable_key(s.get('name'), s.get('api'), n)
                n += 1
            s['key'] = ck
        used.add(ck)
        blob = str(s.get('name') or '') + ' ' + str(s.get('api') or '')
        (nd if any(x in blob for x in NETDISK_KW) else film).append(
            {'owner': '_history', 'cfg': 'retained', 'spider': None, 'site': s})
        now_keys.add(k)
        now_norm.add((norm_name(s.get('name')), str(s.get('api'))))
        carry.append(s)
    # 6) 影视分仓（历史保留站不参与分仓，单独成仓）
    groups = OrderedDict()
    for r in film:
        if r['owner'] == '_history':
            continue
        gk = (r['owner'], r['cfg'], str(r['spider'] or ''))
        groups.setdefault(gk, []).append(r)
    big, small = [], {0: [], 1: []}
    for (owner, cfg, spider), items in groups.items():
        keep = [x['site'] for x in items]
        shell = 1 if any(j in spider for j in SHELL_JARS) else 0
        nm = clean_name(cfg)
        if len(keep) >= 150:
            big.append({'nm': nm, 'sites': keep, 'shell': shell, 'spider': spider or None})
        else:
            small[shell].append(keep)
    g0 = sorted([g for g in big if not g['shell']], key=lambda x: -len(x['sites']))
    g1 = sorted([g for g in big if g['shell']], key=lambda x: -len(x['sites']))

    def pack(pools, shell):
        out, ci = [], 0
        pool = []
        for k in pools:
            pool += k
        while pool:
            ci += 1
            part, pool = pool[:480], pool[480:]
            out.append({'nm': '综合合集' + chr(64 + ci) + ('·带壳' if shell else ''),
                        'sites': part, 'shell': shell})
        return out

    order = []
    order += g0
    order += pack(small[0], 0)
    order += g1
    order += pack(small[1], 1)
    # 历史保留仓只收真正落在影视侧的历史站；carry 里分到网盘的那些已经在网盘仓里了，
    # 再塞一遍就会造成同一个站两处重复、key 冲突
    hist = [r['site'] for r in film if r['owner'] == '_history']
    if hist:
        order.append({'nm': '历史保留·上游已下架', 'sites': hist, 'shell': 0})
    # 6b) 精选仓：白名单里实测能播真片的站，从原仓抽出放到首仓
    wl_path = os.path.join(DIST, 'good_whitelist.json')
    if os.path.exists(wl_path):
        try:
            wl = json.load(open(wl_path, encoding='utf-8'))
        except Exception:
            wl = {}
        wl_keys = set((str(x.get('name')), str(x.get('api')))
                      for x in (wl.get('sites') or []))
        if wl_keys:
            pick = []
            rest = []
            for g in order:
                keep = []
                for s in g['sites']:
                    if (str(s.get('name')), str(s.get('api'))) in wl_keys:
                        pick.append(s)
                    else:
                        keep.append(s)
                g['sites'] = keep
                if keep:
                    rest.append(g)
            # 白名单里出现但上游已没有的，从历史保留里补回来
            got = set((str(s.get('name')), str(s.get('api'))) for s in pick)
            for x in (wl.get('sites') or []):
                k = (str(x.get('name')), str(x.get('api')))
                if k in got or k in now_keys:
                    continue
                s2 = dict(prev.get(k) or {})
                if s2:
                    s2.setdefault('name', k[0])
                    s2.setdefault('api', k[1])
                    s2.setdefault('key', stable_key(k[0], k[1], 0))
                    pick.append(s2)
            if pick:
                rest.insert(0, {'nm': '实测可播·真片', 'sites': pick, 'shell': 0})
            order = rest
    # 7) 落盘
    os.makedirs(LIB, exist_ok=True)
    for f in glob.glob(os.path.join(LIB, '*.json')):
        os.remove(f)
    urls, final = [], []
    for i, r in enumerate(order, 1):
        nm = tag(('带壳 · ' if r['shell'] else '') + r['nm'], len(r['sites']))
        obj = {'name': nm, 'sites': r['sites']}
        if r.get('spider'):
            fsp = fix_jar(r['spider'])
            if fsp:
                obj['spider'] = fsp
        fn = 'f%02d.json' % i
        json.dump(obj, open(os.path.join(LIB, fn), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
        urls.append({'name': nm, 'url': RAW + fn})
        final.append({'name': nm, 'sites': r['sites']})
    json.dump({'urls': urls}, open(os.path.join(DIST, 'film_all.json'), 'w',
                                  encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(final, open(os.path.join(DIST, 'new_film_repos.json'), 'w',
                          encoding='utf-8'), ensure_ascii=False, indent=1)
    # 8) 网盘分仓
    ndg = OrderedDict()
    for r in nd:
        s = r['site']
        blob = str(s.get('name') or '')
        cat = '磁力' if '磁力' in blob else ('玩偶盘' if '玩偶' in blob else
              ('夸克' if '夸克' in blob else ('阿里' if '阿里' in blob else '其他网盘')))
        ndg.setdefault(cat, []).append(s)
    nds = sorted(({'name': tag(k, len(v)), 'sites': v} for k, v in ndg.items()),
                 key=lambda x: -len(x['sites']))
    nurls = []
    for i, r in enumerate(nds, 1):
        fn = 'nd%02d.json' % i
        json.dump(r, open(os.path.join(LIB, fn), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
        nurls.append({'name': r['name'], 'url': RAW + fn})
    json.dump({'urls': nurls}, open(os.path.join(DIST, 'nd_all.json'), 'w',
                                   encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(nds, open(os.path.join(DIST, 'new_nd_repos.json'), 'w',
                        encoding='utf-8'), ensure_ascii=False, indent=1)
    # 9) 自检
    keys = set()
    total = dup = 0
    for f in glob.glob(os.path.join(LIB, '*.json')):
        for s in json.load(open(f, encoding='utf-8'))['sites']:
            total += 1
            k = str(s.get('key'))
            if k in keys:
                dup += 1
            keys.add(k)
    tc = Counter(s.get('type') for f in glob.glob(os.path.join(LIB, '*.json'))
                 for s in json.load(open(f, encoding='utf-8'))['sites'])
    print('影视 %d 仓 / %d 站' % (len(order), sum(len(r['sites']) for r in order)))
    print('网盘 %d 仓 / %d 站' % (len(nds), sum(len(r['sites']) for r in nds)))
    print('历史保留 %d 站' % len(carry))
    print('合计 %d 站  唯一 key %d  重复 %d' % (total, len(keys), dup))
    print('type 分布', dict(tc))


if __name__ == '__main__':
    build()
