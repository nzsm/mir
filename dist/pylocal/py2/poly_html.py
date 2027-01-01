# coding=utf-8
# poly_html.py —— 通用 HTML 影视站模板（XPath 规则 + 候选域名轮询）
#
# 用途：把"没有可用爬虫类 / 原接口已停 / 想自己接任意 HTML 站"的站点，
#       用一份纯 XPath 规则跑起来，并支持多个候选域名自动轮询。
#
# ext 写法（写成 JSON 字符串，或直接给 dict）：
# {
#   "candidates": ["https://a.com", "https://b.com"],
#   "base": "https://a.com",
#   "rule": {
#     "home_path": "/",                                   # 首页路径，可省
#     "list":      "//div[@class='stui-vodlist__box']",    # 列表项节点
#     "title":     ".//a/@title",                          # 条目内取标题
#     "pic":       ".//a/@data-original",                  # 条目内取封面
#     "link":      ".//a/@href",                           # 条目内取详情链接
#     "cat_node":  "//ul[contains(@class,'nav')]//a",      # 分类节点
#     "cat_name":  "./text()",
#     "cat_link":  "./@href",
#     "detail_eps":"//ul[contains(@class,'playlist')]/li/a",  # 详情页剧集
#     "ep_name":   "./text()",
#     "ep_link":   "./@href",
#     "search_path": "/search.php?wd={key}",                # 搜索路径模板
#     "page_mode": "path",                                  # path | query | none
#     "page_path": "{path}_p{pg}.html",                     # 仅在 page_mode=path 用
#     "m3u8":      "//video/@src"                           # 播放页直链特征（可省）
#   }
# }
import json
import re
import requests
from lxml import etree
from base.spider import Spider

UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Mobile Safari/537.36'
DEF_RULE = {
    'home_path': '/',
    'list': '',
    'title': './/a/@title',
    'pic': './/a/@data-original',
    'link': './/a/@href',
    'cat_node': '',
    'cat_name': './text()',
    'cat_link': './@href',
    'detail_eps': '',
    'ep_name': './text()',
    'ep_link': './@href',
    'search_path': '/search.php?wd={key}',
    'search_mode': 'html',
    'detail_by_id': '',
    'page_mode': 'query',
    'page_path': '',
    'm3u8': '',
}


class Spider(Spider):

    def __init__(self):
        self.extend = ''
        self.base = ''
        self.cands = []
        self.rule = dict(DEF_RULE)
        self.hdr = {'User-Agent': UA}

    def getName(self):
        return 'poly_html'

    # ---------- 配置 ----------
    def _cfg(self, extend):
        cfg = extend
        if isinstance(cfg, str):
            s = cfg.strip()
            cfg = json.loads(s) if s.startswith('{') else ({'base': s} if s else {})
        if not isinstance(cfg, dict):
            cfg = {}
        return cfg

    def init(self, extend=""):
        cfg = self._cfg(extend)
        r = cfg.get('rule') or {}
        for k, v in DEF_RULE.items():
            self.rule[k] = r.get(k, v)
        cands = cfg.get('candidates') or cfg.get('hosts') or []
        if isinstance(cands, str):
            cands = [cands]
        base = cfg.get('base') or cfg.get('host') or ''
        seq = ([base] if base else []) + [c for c in cands if c != base]
        self.cands = [c.rstrip('/') for c in seq if c and c.startswith('http')]
        self.base = ''
        # 轮询：首页能打开且 list 规则能命中，则锁定该域名
        for c in self.cands:
            if self._probe(c):
                self.base = c
                break
        if not self.base and self.cands:
            self.base = self.cands[0]

    def _probe(self, host):
        try:
            r = requests.get(host + (self.rule.get('home_path') or '/'),
                             headers=self.hdr, timeout=10, verify=False)
            if r.status_code != 200:
                return False
            r.encoding = self._enc(r)
            if not self.rule.get('list'):
                return True
            doc = etree.HTML(r.text)
            return bool(doc is not None and doc.xpath(self.rule['list']))
        except Exception:
            return False

    @staticmethod
    def _enc(r):
        return r.apparent_encoding if 'charset' not in (r.headers.get('Content-Type') or '').lower() else 'utf-8'

    def _url(self, path):
        p = str(path or '')
        if p.startswith('http'):
            return p
        return self.base + ('' if p.startswith('/') else '/') + p

    def _get_html(self, path):
        u = self._url(path)
        r = requests.get(u, headers=self.hdr, timeout=12, verify=False)
        r.encoding = self._enc(r)
        return etree.HTML(r.text), r.text

    def _one(self, node, expr, default=''):
        try:
            v = node.xpath(expr)
        except Exception:
            return default
        if not v:
            return default
        v = v[0]
        if isinstance(v, str):
            return v.strip()
        return (v.text or '').strip() if hasattr(v, 'text') else str(v)

    # ---------- 分类 ----------
    def homeContent(self, filter):
        classes = []
        try:
            if self.rule.get('cat_node'):
                doc, _ = self._get_html(self.rule.get('home_path') or '/')
                for a in doc.xpath(self.rule['cat_node']):
                    name = self._one(a, self.rule['cat_name'])
                    link = self._one(a, self.rule['cat_link'])
                    name = re.sub(r'\s+', '', name)
                    if name and link and len(name) <= 12:
                        classes.append({'type_id': link, 'type_name': name})
        except Exception as e:
            self.log('homeContent error: %s' % e)
        # 去重
        seen = set()
        out = []
        for c in classes:
            if c['type_name'] in seen:
                continue
            seen.add(c['type_name'])
            out.append(c)
        if not out:
            out = [{'type_id': '/', 'type_name': '全部'}]
        return {'class': out}

    def homeVideoContent(self):
        return {'list': []}

    def _items(self, doc):
        res = []
        if not self.rule.get('list'):
            return res
        for node in doc.xpath(self.rule['list']):
            name = self._one(node, self.rule['title'])
            link = self._one(node, self.rule['link'])
            pic = self._one(node, self.rule['pic'])
            if not pic:
                for alt in ('.//img/@data-src', './/img/@src'):
                    pic = self._one(node, alt)
                    if pic:
                        break
            if not name or not link:
                continue
            res.append({'vod_id': link, 'vod_name': name, 'vod_pic': pic, 'vod_remarks': ''})
        return res

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or '/')
        pg = int(pg or 1)
        path = tid
        mode = self.rule.get('page_mode')
        if pg > 1:
            if mode == 'path' and self.rule.get('page_path'):
                path = str(self.rule['page_path']).replace('{path}', tid.rstrip('/')).replace('{pg}', str(pg))
            elif mode == 'query':
                path = tid + ('&' if '?' in tid else '?') + 'page=%d' % pg
        try:
            doc, _ = self._get_html(path)
        except Exception as e:
            self.log('categoryContent error: %s' % e)
            doc = None
        lst = self._items(doc) if doc is not None else []
        return {'list': lst, 'page': pg, 'pagecount': 1, 'limit': 20, 'total': len(lst)}

    def detailContent(self, ids):
        link = ids[0] if isinstance(ids, list) and ids else ids
        try:
            doc, text = self._get_html(link)
        except Exception as e:
            self.log('detailContent error: %s' % e)
            return {'list': []}
        name = ''
        for expr in ('//h1/text()', '//*[@class="title"]/text()', '//title/text()'):
            name = (doc.xpath(expr) or [''])[0].strip()
            if name:
                break
        name = re.split(r'[-_|]', name)[0].strip()
        eps = []
        if self.rule.get('detail_eps'):
            for a in doc.xpath(self.rule['detail_eps']):
                en = self._one(a, self.rule['ep_name'])
                el = self._one(a, self.rule['ep_link'])
                if el:
                    eps.append('%s$%s' % (en or '正片', self._url(el)))
        pic = ''
        for expr in ('//img[@class="lazyload"]/@data-original', '//div[contains(@class,"pic")]//img/@src'):
            pic = (doc.xpath(expr) or [''])[0]
            if pic:
                break
        node = {'vod_id': str(link), 'vod_name': name, 'vod_pic': self._url(pic) if pic else '',
                'vod_content': '', 'vod_remarks': '',
                'vod_play_from': '本网', 'vod_play_url': '#'.join(eps)}
        if not eps:
            node['vod_play_url'] = ''
        return {'list': [node]}

    def searchContent(self, key, quick, pg="1"):
        mode = self.rule.get('search_mode') or 'html'
        try:
            if mode == 'suggest':
                from urllib.parse import quote as _q
                path = str(self.rule.get('search_path') or '').replace('{key}', _q(key))
                r = requests.get(self._url(path), headers=self.hdr, timeout=12, verify=False)
                r.encoding = 'utf-8'
                d = json.loads(r.text)
                lst = []
                for v in (d.get('list') or []):
                    vid = v.get('id') or v.get('vod_id')
                    nm = v.get('name') or v.get('vod_name') or ''
                    tpl = self.rule.get('detail_by_id') or ''
                    link = str(tpl).replace('{id}', str(vid)) if tpl else self._url('/detail/%s.html' % vid)
                    if nm and vid is not None:
                        lst.append({'vod_id': link, 'vod_name': nm,
                                    'vod_pic': v.get('pic') or v.get('vod_pic') or '', 'vod_remarks': ''})
                return {'list': lst, 'page': int(pg or 1)}
            path = str(self.rule.get('search_path') or '/search.php?wd={key}').replace('{key}', key)
            doc, _ = self._get_html(path)
            lst = self._items(doc)
        except Exception as e:
            self.log('searchContent error: %s' % e)
            lst = []
        return {'list': lst, 'page': int(pg or 1)}

    def playerContent(self, flag, id, vipFlags):
        url = str(id)
        if re.search(r'\.(m3u8|mp4)(\?|$)', url, re.I):
            return {'parse': 0, 'url': url, 'header': self.hdr}
        # 播放页里找直链：优先 player_aaaa 变量（macCMS 系通用）
        try:
            doc, text = self._get_html(url)
            m = re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*</script>', text, re.S)
            if m:
                try:
                    j = json.loads(m.group(1))
                    u = str(j.get('url') or '')
                    if u and u.startswith('http'):
                        return {'parse': 0, 'url': u.replace('\\/', '/'), 'header': self.hdr}
                except Exception:
                    pass
            if self.rule.get('m3u8'):
                v = (doc.xpath(self.rule['m3u8']) or [''])[0]
                if v:
                    return {'parse': 0, 'url': self._url(v), 'header': self.hdr}
            m = re.search(r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', text)
            if m:
                return {'parse': 0, 'url': m.group(1), 'header': self.hdr}
        except Exception:
            pass
        return {'parse': 1, 'url': url, 'header': self.hdr}

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4)(\?|$)', str(url), re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass
