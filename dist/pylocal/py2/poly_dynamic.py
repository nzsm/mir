# coding=utf-8
# poly_dynamic.py —— 苹果CMS(macCMS/provide/vod) 动态接口通用模板
# 关键点：分类/搜索参数由本脚本自己拼 ?ac=detail&t=X&pg=N，
#        绝不依赖播放器追加，避免 api 结尾缺 ? 时 t 被吞掉（所有分类返回同一份全站列表）
# ext 写法：
#   {"candidates":["https://a.com","https://b.com"],"base":"https://a.com"}
#   也可直接给字符串域名。
import json
import re
from urllib.parse import quote
from base.spider import Spider

UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Mobile Safari/537.36'


class Spider(Spider):

    def __init__(self):
        self.extend = ''
        self.cands = []
        self.base = ''
        self.hdr = {'User-Agent': UA, 'Accept': 'application/json,text/plain,*/*'}

    # ---------- 基础 ----------
    def getName(self):
        return 'poly_dynamic'

    def _cfg(self, extend):
        cfg = extend
        if isinstance(cfg, str):
            s = cfg.strip()
            if not s:
                cfg = {}
            else:
                try:
                    cfg = json.loads(s)
                except Exception:
                    cfg = {'base': s}
        if not isinstance(cfg, dict):
            cfg = {}
        return cfg

    def init(self, extend=""):
        cfg = self._cfg(extend)
        cands = cfg.get('candidates') or cfg.get('hosts') or []
        if isinstance(cands, str):
            cands = [cands]
        base = cfg.get('base') or cfg.get('host') or ''
        if base:
            cands = [base] + [c for c in cands if c != base]
        if not cands:
            cands = []
        self.cands = [c.rstrip('/') for c in cands if c]
        self.base = ''
        # 轮询：能返回合法 JSON 的域名锁定为 base
        for c in self.cands:
            if self._probe(c):
                self.base = c
                break
        if not self.base and self.cands:
            self.base = self.cands[0]

    def _probe(self, host):
        for path in ('/?ac=list', '/api.php/provide/vod/?ac=list', '/provide/vod/?ac=list'):
            try:
                r = self.fetch(host + path, headers=self.hdr, timeout=8)
                if r.status_code != 200:
                    continue
                t = r.text.strip()
                if t.startswith('{') and ('"class"' in t or '"list"' in t):
                    json.loads(t)
                    return True
            except Exception:
                continue
        return False

    def _api(self):
        # 记录实际可用的接口前缀（探测时命中的那条路径）
        if not getattr(self, '_prefix', None):
            self._prefix = '/api.php/provide/vod/'
            for p in ('/api.php/provide/vod/', '/provide/vod/', '/'):
                try:
                    r = self.fetch(self.base + p + '?ac=list', headers=self.hdr, timeout=8)
                    if r.status_code == 200 and r.text.strip().startswith('{') and '"class"' in r.text:
                        self._prefix = p
                        break
                except Exception:
                    continue
        return self.base + self._prefix

    def _get(self, params):
        """自己拼参数，保证 ?ac=... 一定带问号；中文等特殊字符做 URL 编码"""
        q = '&'.join('%s=%s' % (k, quote(str(v), safe='')) for k, v in params)
        url = self._api() + '?' + q
        r = self.fetch(url, headers=self.hdr, timeout=12)
        r.encoding = 'utf-8'
        txt = r.text.strip()
        try:
            return json.loads(txt)
        except Exception:
            m = re.search(r'\{.*\}', txt, re.S)
            return json.loads(m.group(0)) if m else {}

    # ---------- 数据 ----------
    def homeContent(self, filter):
        classes = []
        try:
            d = self._get([('ac', 'list')])
            for c in (d.get('class') or []):
                tid = c.get('type_id')
                name = c.get('type_name') or c.get('name') or ''
                if tid is not None and name:
                    classes.append({'type_id': str(tid), 'type_name': str(name)})
        except Exception as e:
            self.log('homeContent error: %s' % e)
        if not classes:
            classes = [{'type_id': str(i), 'type_name': n} for i, n in
                       [(1, '电影'), (2, '连续剧'), (3, '综艺'), (4, '动漫')]]
        return {'class': classes}

    def homeVideoContent(self):
        return {'list': []}

    def _item(self, v):
        return {
            'vod_id': str(v.get('vod_id') or v.get('id') or ''),
            'vod_name': v.get('vod_name') or '',
            'vod_pic': v.get('vod_pic') or '',
            'vod_remarks': v.get('vod_remarks') or '',
        }

    def categoryContent(self, tid, pg, filter, extend):
        pg = str(pg or 1)
        try:
            d = self._get([('ac', 'detail'), ('t', tid), ('pg', pg)])
        except Exception as e:
            self.log('categoryContent error: %s' % e)
            d = {}
        lst = [self._item(v) for v in (d.get('list') or []) if isinstance(v, dict)]
        total = d.get('total') or len(lst)
        pagecount = d.get('pagecount') or 1
        return {'list': lst, 'page': int(pg), 'pagecount': int(pagecount),
                'limit': 20, 'total': int(total)}

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, list) and ids else ids
        try:
            d = self._get([('ac', 'detail'), ('ids', str(vid))])
        except Exception as e:
            self.log('detailContent error: %s' % e)
            d = {}
        arr = d.get('list') or []
        if not arr:
            return {'list': []}
        v = arr[0]
        play_from = []
        play_url = []
        froms = str(v.get('vod_play_from') or '').split('$$$')
        urls = str(v.get('vod_play_url') or '').split('$$$')
        for i, block in enumerate(urls):
            eps = []
            for seg in block.split('#'):
                if '$' in seg:
                    name, link = seg.split('$', 1)
                else:
                    name, link = '正片', seg
                if link:
                    eps.append('%s$%s' % (name, link))
            if eps:
                play_from.append(froms[i] if i < len(froms) and froms[i] else '线路%d' % (i + 1))
                play_url.append('#'.join(eps))
        node = {
            'vod_id': str(v.get('vod_id') or vid),
            'vod_name': v.get('vod_name') or '',
            'vod_pic': v.get('vod_pic') or '',
            'vod_year': v.get('vod_year') or '',
            'vod_area': v.get('vod_area') or '',
            'vod_remarks': v.get('vod_remarks') or '',
            'vod_actor': v.get('vod_actor') or '',
            'vod_director': v.get('vod_director') or '',
            'vod_content': re.sub(r'<[^>]+>', '', str(v.get('vod_content') or '')),
            'vod_play_from': '$$$'.join(play_from),
            'vod_play_url': '$$$'.join(play_url),
        }
        return {'list': [node]}

    def searchContent(self, key, quick, pg="1"):
        try:
            d = self._get([('ac', 'detail'), ('wd', key), ('pg', str(pg or 1))])
        except Exception as e:
            self.log('searchContent error: %s' % e)
            d = {}
        lst = [self._item(v) for v in (d.get('list') or []) if isinstance(v, dict)]
        return {'list': lst, 'page': int(pg or 1)}

    def playerContent(self, flag, id, vipFlags):
        url = str(id)
        if re.search(r'\.(m3u8|mp4)(\?|$)', url, re.I):
            return {'parse': 0, 'url': url, 'header': self.hdr}
        return {'parse': 1, 'url': url, 'header': self.hdr}

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4)(\?|$)', str(url), re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass
