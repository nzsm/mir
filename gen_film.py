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
import json
import os, glob, re, hashlib, urllib.parse, unicodedata
from urllib.parse import unquote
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
    """站点唯一 key。idx=0 时与原值完全一致（老 key 不变），idx>0 追加序号。
    注意 idx 必须参与结果，否则 stable_key(...,0) 与 stable_key(...,1) 相同，
    调用方 while k in used 的循环会永远退不出来（曾导致生成器卡死超时）。"""
    h = hashlib.md5(('%s|%s' % (name, api)).encode('utf-8')).hexdigest()[:9]
    return 'z' + h + ('' if not idx else str(idx))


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


_RE_WS = re.compile(r'\s+')


def norm_name(n):
    """站名归一化：去 emoji 变体选择符、统一全半角、去首尾空白。
    老库和新库同一站的名字常差一个 VS16(U+FE0F)，直接比字符串会误判成两个站。
    """
    s = unicodedata.normalize('NFKC', str(n or ''))
    s = s.replace('\ufe0f', '').replace('\u200d', '')
    return _RE_WS.sub('', s).strip()   # 去所有空白：'瓜子 app' 与 '瓜子app' 算同一站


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


# 上游仓目录名 → 播放器里显示的中文仓名。
# 老库里有中文名的站走 keep2.json 的老仓名，剩下没有中文名的新站按这里归类，
# 免得仓名显示成 cece / wang-sex 这种文件名。
OWNER_ZH = {
    'woshishiq1__hipy-drpy2': '脚本仓·hipy-drpy2',
    'wen9180__ziyong': '自用仓',
    'franksun1211__TXT': '凡星仓·TXT',
    'xiaohuonihao__baohe': '宝盒仓',
    'franksun1211__TVBOX': '凡星仓·TVBOX',
    'asdjkl66__TVbox': '乐哥仓·TVbox',
    'rrzt__homeday': 'homeday仓',
    'sky4726__sk': 'sky4726仓',
    'xwyjc__aliluya': '阿里路亚仓',
    'xiaoheiwawa__IPTV': '小黑娃仓·IPTV',
    'xiaohuonihao__iptv': '宝盒仓·IPTV',
    'wliqi495-create__jaychouqq': '周杰伦仓',
}


_LEGACY_CACHE = {}


_JAR_CLS = None


_JAR2 = None
_CLS2JAR = None
def jar_map():
    global _JAR2, _CLS2JAR
    if _JAR2 is not None:
        return _JAR2, _CLS2JAR
    fp = os.path.join(DIST, 'jar_classes_map.json')
    _JAR2, _CLS2JAR = {}, {}
    try:
        raw = json.load(open(fp, encoding='utf-8'))
    except Exception:
        raw = {}
    for b, cl in raw.items():
        _JAR2[b] = set(cl)
    # 类越少的包优先，避免为了一个类塞进几 MB 的大包
    for b in sorted(_JAR2, key=lambda x: len(_JAR2[x])):
        for c in _JAR2[b]:
            _CLS2JAR.setdefault(c, b)
    return _JAR2, _CLS2JAR


def pick_jar(cls, cur, sp):
    """给类名配一个真正含它的引擎包：先站级、再仓级、最后挑最小的含该类包"""
    jm, c2j = jar_map()
    for cand in (cur, sp):
        b = os.path.basename(str(cand or ''))
        if b and cls in jm.get(b, ()):
            return str(cand)
    b = c2j.get(cls)
    if b:
        return RAW_JAR + b
    return None


def jar_classes():
    jm, _ = jar_map()
    if not jm:
        return set()
    return set().union(*jm.values())


def build_legacy_names():
    """老仓名表：keep2.json 里记录了 film_lib 每个仓文件对应的中文仓名。
    用户是按这些中文名在播放器里认仓的（🔥关注公众号乐哥影视、🎃旺旺秒播…），
    重建时必须沿用，否则站全在、仓名全变，他就找不到原来的仓。"""
    out = {}
    kp = os.path.join(DIST, 'keep2.json')
    if not os.path.exists(kp):
        return out
    try:
        rows = json.load(open(kp, encoding='utf-8'))
    except Exception:
        return out
    for r in rows:
        nm = str(r.get('name') or '')
        if not nm:
            continue
        # 老仓名自带“等N站”，tag() 还会再拼“（N站）”，去掉后缀免得重复
        nm = re.sub(r'等\d+站', '', nm).strip() or nm
        p = os.path.join(DIST, 'film_lib', str(r.get('file') or ''))
        if not os.path.exists(p):
            continue
        try:
            o = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        for s in o.get('sites') or []:
            out[(norm_name(s.get('name')), norm_api(s.get('api')))] = nm
    return out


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
    # 2) 全局去重（归一化站名, api, jar）
    # 同一站在不同上游仓会带不同空格/变体符，jar 不同则是不同引擎要保留，故 key 含 jar
    uniq = OrderedDict()
    dups = 0
    for r in rows:
        s = r['site']
        k = (norm_name(s.get('name')), norm_api(s.get('api')),
             str(s.get('jar') or ''))
        if k not in uniq:
            uniq[k] = r
        else:
            dups += 1
    print('uniq 去重掉 %d 个重复站，剩 %d' % (dups, len(uniq)))
    print('[1 去重完成]', flush=True)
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
    print('[2 key完成]', flush=True)
    # 4) 影视 / 网盘 分流
    film, nd = [], []
    for r in uniq.values():
        s = r['site']
        blob = str(s.get('name') or '') + ' ' + str(s.get('api') or '')
        (nd if any(k in blob for k in NETDISK_KW) else film).append(r)
    print('[3 分流完成]', flush=True)
    # 5) 只增不删：补入上版有、这版没有的站
    prev = load_previous()
    now_keys = set((str(r['site'].get('name')), str(r['site'].get('api')),
                    str(r['site'].get('jar') or '')) for r in film + nd)
    now_norm = set((norm_name(r['site'].get('name')), str(r['site'].get('api')),
                    str(r['site'].get('jar') or '')) for r in film + nd)
    carry = []
    for k, s in prev.items():
        if k in now_keys:
            continue
        # 再按归一化名称比一次：老库里的站名可能带/不带 emoji 变体符(VS16)，
        # 直接比字符串会把同一站当成两个，落库后 key 冲突
        if (norm_name(s.get('name')), str(s.get('api')),
                str(s.get('jar') or '')) in now_norm:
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
        now_norm.add((norm_name(s.get('name')), str(s.get('api')),
                      str(s.get('jar') or '')))
        carry.append(s)
    print('[4 历史补入完成]', flush=True)
    # 6) 影视分仓（历史保留站不参与分仓，单独成仓）
    legacy = _LEGACY_CACHE or build_legacy_names()
    JAR_CLS = jar_classes()
    print('[引擎类名 %d 个]' % len(JAR_CLS), flush=True)
    groups = OrderedDict()
    for r in film:
        if r['owner'] == '_history':
            continue
        s = r['site']
        # 类名站先查引擎有没有这个类：缺类的单独隔离，免得它在主仓里点开就是网页嗅探/公告页
        _api = str(s.get('api') or '')
        gname = None
        if _api.startswith('csp_'):
            _jm, _ = jar_map()
            _cls = _api[4:]
            _cur = os.path.basename(unquote(str(s.get('jar') or '')))
            _sp = os.path.basename(str(r.get('spider') or ''))
            # 只看这个站真正会加载的那个包，全库有别的包含这个类没用
            if _cls not in _jm.get(_cur, ()) and _cls not in _jm.get(_sp, ()):
                _hit = pick_jar(_cls, s.get('jar'), r.get('spider'))
                if _hit:
                    s['jar'] = _hit
                else:
                    gname = '⛔引擎缺失·待补（点开无法加载）'
        if not gname:
            gname = legacy.get((norm_name(s.get('name')), norm_api(s.get('api'))))
            if not gname:
                gname = OWNER_ZH.get(r['owner']) or clean_name(r['cfg'])
        gk = (gname or clean_name(r['cfg']),)
        groups.setdefault(gk, []).append(r)
    # 每个上游仓单独成一条多仓条目（仓名沿用上游原名+站数），不合并成“综合合集”：
    # 用户在播放器里是按上游仓辨认的，合并后他找不到原来的仓
    order, seen_nm = [], {}
    for (gname,), items in groups.items():
        keep = [x['site'] for x in items]
        sp = ''
        for x in items:
            sp = str(x.get('spider') or '')
            if sp:
                break
        shell = 1 if any(j in sp for j in SHELL_JARS) else 0
        nm = gname or '未命名仓'
        if nm in seen_nm:                 # 不同上游仓撞了同名，加序号区分，不丢掉仓
            seen_nm[nm] += 1
            nm = '%s(%d)' % (nm, seen_nm[nm])
        else:
            seen_nm[nm] = 1
        order.append({'nm': nm, 'sites': keep, 'shell': shell, 'spider': sp or None})
    # 干净仓在前（站多的靠前），带壳仓统一排最后
    def _rank(g):
        return (2 if g['nm'].startswith('⛔') else 0, -len(g['sites']))
    g0 = sorted([g for g in order if not g['shell']], key=_rank)
    g1 = sorted([g for g in order if g['shell']], key=_rank)
    # 超大仓切片：单仓几千站播放器加载会卡，按 ≤900 站切块，仓名保留原名加序号
    def _slice(gs):
        out = []
        for g in gs:
            ss = g['sites']
            if len(ss) > 1800:
                for i, j in enumerate(range(0, len(ss), 900), 1):
                    out.append(dict(g, sites=ss[j:j + 900],
                                    nm='%s(%d)' % (g['nm'], i)))
            else:
                out.append(g)
        return out
    g0, g1 = _slice(g0), _slice(g1)

    order = g0 + g1
    # 历史保留仓只收真正落在影视侧的历史站；carry 里分到网盘的那些已经在网盘仓里了，
    # 再塞一遍就会造成同一个站两处重复、key 冲突
    hist = [r['site'] for r in film if r['owner'] == '_history']
    if hist:
        order.append({'nm': '历史保留·上游已下架', 'sites': hist, 'shell': 0})
    print('[5 分仓完成]', flush=True)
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
    print('[6 白名单完成]', flush=True)
    # 6b2) 老库名字级兜底：film_lib 里有、当前库里没有的站（同 api 但站名不同也算一站，
    # 比如“360｜采集”和“360”），一律补进历史保留仓，确保只增不删
    _have = set((norm_name(s.get('name')), norm_api(s.get('api')))
                for r in order for s in r['sites'])
    _ex, _keys = [], set(str(s.get('key')) for r in order for s in r['sites'])
    for _p in sorted(glob.glob(os.path.join(DIST, 'film_lib', '*.json'))):
        try:
            _o = json.load(open(_p, encoding='utf-8'))
        except Exception:
            continue
        for _s in _o.get('sites') or []:
            _kk = (norm_name(_s.get('name')), norm_api(_s.get('api')))
            if _kk in _have:
                continue
            _have.add(_kk)
            _s2 = dict(_s)
            _s2['api'] = norm_api(_s2.get('api'))
            _k = str(_s2.get('key') or '') or stable_key(_s2.get('name'), _s2.get('api'), 0)
            _n = 1
            while _k in _keys:
                _k = stable_key(_s2.get('name'), _s2.get('api'), _n)
                _n += 1
            _s2['key'] = _k
            _keys.add(_k)
            _ex.append(_s2)
    if _ex:
        print('[老库兜底补入 %d 站]' % len(_ex), flush=True)
        for _r in order:
            if _r['nm'].startswith('历史保留'):
                _r['sites'].extend(_ex)
                break
        else:
            order.append({'nm': '历史保留·上游已下架', 'sites': _ex, 'shell': 0})
    # 6b3) 统一配包：历史库兜底、上游 carry 进来的站绕过了分仓逻辑，
    # 这里对全库 csp_ 站再按"自己实际引用的包"校验一遍，类不在就换包
    _jm2, _ = jar_map()
    _fixn = 0
    for _r in order:
        _sp = os.path.basename(str(_r.get('spider') or ''))
        for _s in _r['sites']:
            _a = str(_s.get('api') or '')
            if not _a.startswith('csp_'):
                continue
            _c = _a[4:]
            _cur2 = os.path.basename(unquote(str(_s.get('jar') or '')))
            if _c in _jm2.get(_cur2, ()) or _c in _jm2.get(_sp, ()):
                continue
            _h = pick_jar(_c, _s.get('jar'), _r.get('spider'))
            if _h:
                _s['jar'] = _h
                _fixn += 1
    print('[统一配包修正 %d 站]' % _fixn, flush=True)

    # 6b4) 采集站转 poly 动态源：同一批站直连被 CF 拦时，改成 type3 + 通用脚本，
    # 好处是失败静默返回空、不抛异常，且 ext.candidates 可以随时加备用域名
    POLY = 'https://raw.githubusercontent.com/nzsm/mir/main/dist/py/poly_dynamic.py'
    _n_poly = 0
    for _r in order:
        for _s in _r['sites']:
            if str(_s.get('type')) != '1':
                continue
            _ap = str(_s.get('api') or '').split('?')[0]
            _i = _ap.find('/api.php/provide/vod')
            if _i <= 0:
                continue
            _host = _ap[:_i].rstrip('/')
            _path = _ap[_i:]
            if not _path.startswith('/'):
                _path = '/' + _path
            _bare = _host.replace('://www.', '://')
            _cands = []
            for _c in (_bare, _bare.replace('://', '://www.')):
                if _c not in _cands:
                    _cands.append(_c)
            _s['type'] = 3
            _s['api'] = POLY
            _s['ext'] = {'candidates': _cands, 'api': _path,
                         'name': str(_s.get('name') or '')}
            _n_poly += 1
    print('[转 poly 动态源 %d 站]' % _n_poly, flush=True)

    # 兜底纠正：历史库补入的站可能带着上一版拼错的脚本地址
    _bad = '/dist/new_lib/dist/py/poly_dynamic.py'
    _good = '/dist/py/poly_dynamic.py'
    for _r in order:
        for _s in _r['sites']:
            _a = str(_s.get('api') or '')
            if _bad in _a:
                _s['api'] = _a.replace(_bad, _good)
            _e = _s.get('ext')
            if isinstance(_e, dict) and isinstance(_e.get('candidates'), list):
                _c = []
                for _x in _e['candidates']:
                    if _x not in _c:
                        _c.append(_x)
                _e['candidates'] = _c

    # 6c) 落盘前兜底去重：历史补入的站可能和主库里的站是同一个（名字只差空格/竖线），
    # 同一个站出现两次会让播放器里看到两个一模一样的条目，只保留先出现的那份
    _seen = set()
    for r in order:
        out = []
        for s in r['sites']:
            # 转 poly 后 api 都指向同一个脚本，必须把候选域名算进去，
            # 否则同名但不同源站的采集站会被误判成同一个而合并掉
            _ext = s.get('ext')
            _ek = ''
            if isinstance(_ext, dict) and _ext.get('candidates'):
                _ek = '|'.join(str(x) for x in _ext['candidates'])
            elif _ext:
                _ek = str(_ext)[:120]
            kk = (norm_name(s.get('name')), norm_api(s.get('api')),
                  str(s.get('jar') or ''), _ek)
            if kk in _seen:
                continue
            _seen.add(kk)
            out.append(s)
        r['sites'] = out
    order = [r for r in order if r['sites']]
    print('[7 兜底去重完成]', flush=True)
    # 6d) 再走一遍 key 唯一化：老库补入的站可能带着旧 key，与现有站撞车
    _uk = set()
    for r in order:
        for st in r['sites']:
            k = str(st.get('key') or '').strip()
            if not k or k in _uk:
                k = stable_key(st.get('name'), st.get('api'), 0)
                n = 1
                while k in _uk:
                    k = stable_key(st.get('name'), st.get('api'), n)
                    n += 1
                st['key'] = k
            _uk.add(k)
    # 6e) 落盘前按 key 去重：同一个站点对象可能同时挂在白名单仓和原仓里，
    # 共享对象会让同一个 key 被写进两个仓，播放器看到两条一样的记录
    # 网盘站只走网盘入口，影视入口里重复出现的同一站要去掉（同一个 key 会显示成两条）
    _wr = set(str((x.get('site') or x).get('key') or '') for x in nd)
    for r in order:
        keep2 = []
        for st in r['sites']:
            k = str(st.get('key') or '')
            if k in _wr:
                continue
            _wr.add(k)
            keep2.append(st)
        r['sites'] = keep2
    order = [r for r in order if r['sites']]
    # 7) 落盘
    os.makedirs(LIB, exist_ok=True)
    for f in glob.glob(os.path.join(LIB, '*.json')):
        os.remove(f)
    urls, final = [], []
    for i, r in enumerate(order, 1):
        _pfx = '' if str(r['nm']).startswith('⛔') else ('带壳 · ' if r['shell'] else '')
        nm = tag(_pfx + r['nm'], len(r['sites']))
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
