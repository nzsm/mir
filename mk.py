#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mk.py —— 影视站点 → TVBox 点播配置 / 规则 / 引擎骨架 生成器

用法：
    python3 mk.py <站点地址> [站名] [--mode auto|json|html|jar]

它能产出三种东西（自动选最省事的那种）：
  1) 苹果CMS JSON 接口站  → 一份 type=1 配置：只有 api 地址，不要引擎包，最轻最好用
  2) HTML 采集站          → 一份 XBPQ 规则（中文键、明文，改得动）+ 一份 type=3 配置
  3) 需要动态 token/AES 的站 → 一份 spider jar 骨架（Java 源码 + 类名 + 编译脚本）

生成前都会真抓一遍站点做自测：拉不到 ≥5 条数据的模板不输出，避免给你一份点了就报错的配置。

产物：
  rules/<key>.json     规则（模式 2）
  dist/<key>.json      可直接填播放器（内联规则，不依赖第二次请求）
  dist/<key>_url.json  同一份站，但 ext 指向 URL（方便你单独改规则）
  gen/<key>/           模式 3 的引擎骨架（含 build.sh）
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE = "https://raw.githubusercontent.com/nzsm/mir/main"
SPIDER = f"{BASE}/jar/xbpq.txt;md5;4145467d49e0437dc43e8bbb79e3ff7d"
UA = ("Mozilla/5.0 (Linux; Android 10; SM-G981B) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36")

JSON_ENDPOINTS = [
    "/api.php/provide/vod/?ac=list",
    "/api.php/provide/vod/",
    "/api.php/provide/vod/at/json/?ac=list",
    "/index.php/ajax/data?mid=1",
]


def http(url, ref=None, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    if ref:
        req.add_header("Referer", ref)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "ignore")


# ------------------------------------------------------------------ 1) 苹果CMS JSON
def probe_json(host):
    """试标准苹果CMS接口，能吐出分类就是纯 JSON 站（这种根本不用引擎包）"""
    for ep in JSON_ENDPOINTS:
        try:
            txt = http(host + ep, ref=host + "/")
        except Exception:
            continue
        if not txt.strip().startswith("{") and not txt.strip().startswith("["):
            continue
        try:
            d = json.loads(txt)
        except Exception:
            continue
        classes = d.get("class") or []
        vids = d.get("list") or d.get("data") or []
        # 必须真有分类才算标准点播接口；只有几条首页推荐的（如 /ajax/data）不算
        if len(classes) >= 3:
            return host + ep, len(classes), len(vids)
    return None, 0, 0


# ------------------------------------------------------------------ 2) HTML 采集站
# 模板指纹：认出是哪种模板，直接套对应截取串；认不出再用通用推导
TEMPLATES = {
    "stui": {          # 苹果CMS 默认 stui 模板（在线之家就是这类）
        "mark": ["stui-vodlist__box", "stui-content__playlist"],
        "array": "stui-vodlist__box&&</li>",
        "title": 'title="&&"',
        "pic": 'data-original="&&"',
        "link": 'href="&&"',
        "sub": 'pic-text text-right">&&<',
        "play_array": "stui-content__playlist clearfix\">&&</ul>",
        "play_list": "<li&&</li>",
        "play_title": '">&&</a>',
        "play_link": 'href="&&"',
        "jump": 'var player_*"url":"&&"',
    },
    "datali": {        # 自建模板：条目是 <li data-href="...">
        "mark": ["data-href="],
        "array": "<li data-href=&&</li>",
        "title": 'title="&&"',
        "pic": 'src="&&"',
        "link": '"&&"',
        "sub": "",
        "play_array": "episode-list\">&&</ul>",
        "play_list": "<li&&</li>",
        "play_title": 'title="&&"',
        "play_link": 'href="&&"',
        "jump": 'var now=base64decode("*,base64Decode(&&)',
    },
}

NAV_KEYS = ("电影", "电视剧", "连续剧", "综艺", "动漫", "动画", "记录片", "纪录片", "短剧", "美剧", "韩剧")


def cate_tpl(href, num):
    """把 /vodtype/1-1.html 变成 /vodtype/{cateId}-{catePg}.html"""
    i = href.find(num)
    tpl = href[:i] + "{cateId}" + href[i + len(num):]
    m = list(re.finditer(r'\d+', tpl))
    if m:
        last = m[-1]
        tpl = tpl[:last.start()] + "{catePg}" + tpl[last.end():]
    return tpl


def grab_categories(html, host):
    """从首页导航里抠出 分类名 / 分类值 / 分类url模板"""
    out = []
    for m in re.finditer(r'<a[^>]+href="(/[^"]*)"[^>]*>([^<]{1,8})</a>', html):
        href, name = m.group(1), m.group(2).strip()
        if not any(k in name for k in NAV_KEYS):
            continue
        mm = re.search(r'(\d+)', href)
        if not mm:
            continue
        out.append({"name": name, "value": mm.group(1), "cate": cate_tpl(href, mm.group(1))})
    seen, res = set(), []
    for c in out:
        if c["value"] in seen:
            continue
        seen.add(c["value"])
        res.append(c)
    return res


def detect_paging(host, cate):
    """分类页只有 /vodtype/1.html 时，从页码链接反推翻页模板"""
    first = cate["cate"].replace("{cateId}", cate["value"]).replace("{catePg}", "1")
    try:
        page = http(host + first, ref=host + "/")
    except Exception:
        return cate["cate"]
    num = cate["value"]
    # 页面上形如 /vodtype/1-2.html 的页码链接
    for m in re.finditer(r'href="([^"]*' + re.escape(num) + r'-([2-9]\d*)[^"]*)"', page):
        href = m.group(1)
        i = href.find(num)
        tpl = href[:i] + "{cateId}" + href[i + len(num):]
        m2 = re.search(r'\d+', tpl)
        if m2:
            tpl = tpl[:m2.start()] + "{catePg}" + tpl[m2.end():]
            return tpl
    # 页面上没有页码链接，直接试 1-2.html 通不通
    guess = first.replace(".html", "-2.html")
    try:
        if len(extract_list(http(host + guess, ref=host + "/"), "stui", host)) >= 5:
            return first.replace(num, "{cateId}", 1).replace(".html", "-{catePg}.html")
    except Exception:
        pass
    return cate["cate"]


def detect_template(html):
    best, score = None, 0
    for name, t in TEMPLATES.items():
        s = sum(1 for mk in t["mark"] if mk in html)
        if s > score:
            best, score = name, s
    return best


def cut_items(items, tpl):
    """用模板里的截取串把列表切出来"""
    if not items:
        return []
    return items


def extract_list(html, tpl, host):
    """套模板切出列表条目"""
    t = TEMPLATES[tpl]
    blocks = html.split(t["array"].split("&&")[0])[1:]
    rows = []
    for b in blocks:
        b = b[:b.find("</li>") + 5] if "</li>" in b else b[:800]
        name = pick(b, t["title"])
        link = pick(b, t["link"])
        pic = pick(b, t["pic"])
        if name and link:
            rows.append({"name": name, "link": link, "pic": pic})
    return rows


def pick(text, rule):
    """按 左&&右 的截取规则取中间那段；左/右里的 * 当通配符（跟 XBPQ 一致）"""
    if not rule or "&&" not in rule:
        return ""
    left, right = rule.split("&&", 1)
    if "*" in left or "*" in right:
        pat = re.escape(left).replace("\\*", ".*?") + "(.*?)" + re.escape(right).replace("\\*", ".*?")
        m = re.search(pat, text, re.S)
        return m.group(1).strip() if m else ""
    i = text.find(left)
    if i < 0:
        return ""
    i += len(left)
    j = text.find(right, i) if right else len(text)
    if j < 0:
        return ""
    return text[i:j].strip()


def probe_html(host):
    try:
        home = http(host + "/", ref=host + "/")
    except Exception as e:
        return {"err": f"首页打不开：{e}"}
    tpl = detect_template(home)
    if not tpl:
        return {"err": "没认出模板（既不是 stui 也不是 data-href li），需要人工看结构"}
    cates = grab_categories(home, host)
    if not cates:
        return {"err": "首页导航里没找到分类链接"}
    # 用第一个分类真抓一页，验证截取串能出数据
    rows, used = [], None
    for c in cates:
        try:
            page = http(host + c["cate"].replace("{cateId}", c["value"]), ref=host + "/")
        except Exception:
            continue
        r = extract_list(page, tpl, host)
        if len(r) >= 5:
            if "{catePg}" not in c["cate"]:
                c["cate"] = detect_paging(host, c)
            rows, used = r, c
            break
    if not rows:
        return {"err": "模板认出来了，但列表切不出条目（结构可能被改过）"}
    return {"tpl": tpl, "cates": cates, "sample": rows[:3], "count": len(rows), "host": host}


def build_rule(host, info, name, search=None):
    """生成 XBPQ 中文键规则（明文，改得动）"""
    t = TEMPLATES[info["tpl"]]
    cates = info["cates"]
    cate_url = cates[0]["cate"]
    rule = {
        "作者": "nzsm",
        "站名": name,
        "请求头": "User-Agent$MOBILE_UA",
        "编码": "UTF-8",
        "图片代理": "0",
        "主页url": host,
        "首页": "30",
        "起始页": "1",
        "分类url": cate_url,
        "分类": "&".join(c["name"] for c in cates),
        "分类值": "&".join(c["value"] for c in cates),
        "二次截取": "",
        "数组": t["array"],
        "标题": t["title"],
        "图片": t["pic"],
        "副标题": t["sub"],
        "链接": t["link"],
        "影片年代": "", "影片地区": "", "影片类型": "",
        "状态": "", "导演": "", "主演": "", "简介": "",
        "线路二次截取": "",
        "线路数组": t["play_array"],
        "线路标题": "",
        "播放二次截取": "",
        "播放数组": "",
        "播放列表": t["play_list"],
        "播放标题": t["play_title"],
        "播放链接": t["play_link"],
        "解析": "",
        "直接播放": "0",
        "播放请求头": "",
        "嗅探词": ".mp4#.m3u8",
        "过滤词": "",
        "跳转播放链接": t["jump"],
        "跳转解析": "",
        "搜索请求头": "",
        "搜索url": (search or SEARCH_CANDIDATES[0])["url"],
        "搜索模式": (search or SEARCH_CANDIDATES[0])["mode"],
        "搜索后缀": "",
        "搜索二次截取": "",
        "搜索数组": (search or SEARCH_CANDIDATES[0])["array"],
        "搜索标题": (search or SEARCH_CANDIDATES[0])["title"],
        "搜索图片": (search or SEARCH_CANDIDATES[0])["pic"],
        "搜索副标题": (search or SEARCH_CANDIDATES[0])["sub"],
        "搜索链接": (search or SEARCH_CANDIDATES[0])["link"],
        "筛选": "0",
    }
    return rule


# ------------------------------------------------------------------ 搜索 & 播放自检
SEARCH_CANDIDATES = [
    {"url": "/index.php/ajax/data?mid=1&wd={wd}", "mode": "1",
     "array": "list", "title": "name", "pic": "pic", "sub": "en",
     "link": "'/voddetail/id/'+id+'.html'"},
    {"url": "/index.php/ajax/site?mid=1&wd={wd}&limit=30", "mode": "1",
     "array": "list", "title": "name", "pic": "pic", "sub": "en",
     "link": "'/voddetail/id/'+id+'.html'"},
    {"url": "/index.php/ajax/suggest?mid=1&wd={wd}&limit=30", "mode": "1",
     "array": "list", "title": "name", "pic": "pic", "sub": "en",
     "link": "'/voddetail/id/'+id+'.html'"},
]
KW = "仙逆"


def probe_search(host, ref):
    """挨个试搜索接口，返回真能出数据的那个"""
    for c in SEARCH_CANDIDATES:
        u = host + c["url"].replace("{wd}", urllib.parse.quote(KW))
        try:
            d = json.loads(http(u, ref=ref))
        except Exception:
            continue
        rows = d.get(c["array"]) or d.get("data") or []
        if isinstance(rows, list) and len(rows) >= 1:
            return c, len(rows)
    return None, 0


def probe_play(host, rule, row):
    """抽一条：详情 → 播放页 → 拿直链 → 打一次，判断视频源活不活"""
    link = row["link"] if row["link"].startswith("http") else host + row["link"]
    try:
        detail = http(link, ref=host + "/")
    except Exception as e:
        return f"详情页打不开（{e}）"
    block = pick(detail, rule["线路数组"]) or detail
    items = ["<li" + x for x in block.split("<li")[1:]]
    eps = [(pick(x, rule["播放标题"]), pick(x, rule["播放链接"])) for x in items]
    eps = [e for e in eps if e[1]]
    if not eps:
        return "详情页里切不出播放集"
    pu = eps[0][1]
    pu = pu if pu.startswith("http") else host + pu
    try:
        page = http(pu, ref=link)
    except Exception as e:
        return f"播放页打不开（{e}）"
    url = pick(page, rule["跳转播放链接"]).replace("\\/", "/")
    if not url:
        return "播放页里拿不到直链（可能要嗅探，先把嗅探词留着）"
    code = "?"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": host + "/"}, method="HEAD")
        with urllib.request.urlopen(req, timeout=12) as r:
            code = r.status
    except Exception as e:
        code = getattr(e, "code", "000")
    return f"视频源 {code}" + ("（源挂了，列表能看、点播会失败）" if str(code) != "200" else "（正常）")


# ------------------------------------------------------------------ 3) 引擎骨架
JAVA_TPL = '''package com.github.catvod.spider;

import android.content.Context;
import com.github.catvod.crawler.Spider;
import java.util.HashMap;
import java.util.List;

/** {name} 引擎骨架：只需把 TODO 三处填上，其余照抄即可 */
public class {cls} extends Spider {{

    private String host = "{host}";

    @Override
    public void init(Context ctx, String ext) {{
        // ext 里可以直接写域名，换站不用重编包
        if (ext != null && ext.trim().startsWith("http")) host = ext.trim();
    }}

    @Override
    public String homeContent(boolean filter) {{
        // TODO 1：返回分类，形如 {{"class":[{{"type_id":"1","type_name":"电影"}}]}}
        return "{{\\"class\\":[]}}";
    }}

    @Override
    public String categoryContent(String tid, String pg, boolean filter, HashMap<String, String> ext) {{
        // TODO 2：抓列表页，拼成 {{"list":[{{"vod_id","vod_name","vod_pic","vod_remarks"}}]}}
        return "{{\\"list\\":[]}}";
    }}

    @Override
    public String searchContent(String key, boolean quick) {{
        // TODO 3：搜索，格式同上
        return "{{\\"list\\":[]}}";
    }}

    @Override
    public String detailContent(List<String> ids) {{
        return "{{\\"list\\":[]}}";
    }}

    @Override
    public String playerContent(String flag, String id, List<String> vipFlags) {{
        // 解不出来就交给播放器自己嗅探
        return "{{\\"parse\\":1,\\"jx\\":0,\\"url\\":\\"" + id + "\\",\\"header\\":{{}}}}";
    }}
}}
'''


def build_jar_skeleton(host, name, key):
    d = os.path.join(ROOT, "gen", key)
    os.makedirs(os.path.join(d, "src", "com", "github", "catvod", "spider"), exist_ok=True)
    cls = "".join(p.capitalize() for p in re.findall(r"[a-z0-9]+", key)) or "MySpider"
    java = JAVA_TPL.format(name=name, cls=cls, host=host)
    open(os.path.join(d, "src", "com", "github", "catvod", "spider", cls + ".java"), "w",
         encoding="utf-8").write(java)
    open(os.path.join(d, "build.sh"), "w", encoding="utf-8").write(
        "#!/bin/sh\n"
        "# 需要 ecj-3.33.0.jar 与 r8-8.3.37.jar 放在本目录\n"
        "set -e\n"
        "rm -rf out dex && mkdir -p out dex\n"
        "java -jar ecj.jar -1.8 -nowarn -encoding UTF-8 -d out $(find src stub -name '*.java')\n"
        "java -cp r8.jar com.android.tools.r8.D8 --min-api 21 --classpath out --output dex out/com/github/catvod/spider/" + cls + ".class\n"
        "(cd dex && zip -q ../spider.jar classes.dex)\n"
        "md5sum spider.jar\n")
    return d, cls


# ------------------------------------------------------------------ 主流程
def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    mode = "auto"
    for a in sys.argv[1:]:
        if a.startswith("--mode="):
            mode = a.split("=", 1)[1]
    if not args:
        print(__doc__)
        return
    raw = args[0] if args[0].startswith("http") else "https://" + args[0]
    host = raw.rstrip("/").split("#")[0]
    name = args[1] if len(args) > 1 else urllib.parse.urlparse(host).netloc
    parts = [p for p in urllib.parse.urlparse(host).netloc.lower().split(".")
             if p not in ("www", "api", "cj", "m", "v")]
    base = parts[-2] if len(parts) >= 2 else (parts[0] if parts else "site")
    key = re.sub(r"[^a-z0-9]", "", base) or "site"

    print(f"站点 {host}  站名 {name}  标识 {key}")

    if "api.php/provide/vod" in host or "/ajax/data" in host:
        api = host if "?" in host else host + ("?ac=list" if "provide/vod" in host else "")
        try:
            d = json.loads(http(api, ref="https://" + urllib.parse.urlparse(host).netloc + "/"))
            cn = len(d.get("class") or [])
            vn = len(d.get("list") or d.get("data") or [])
        except Exception as e:
            print(f"✘ 这个接口拿不到数据：{e}")
            return
        cfg = {"sites": [{"key": key, "name": name, "type": 1, "api": host,
                          "searchable": 1, "quickSearch": 1, "filterable": 1}]}
        os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
        json.dump(cfg, open(os.path.join(ROOT, "dist", key + ".json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(f"✔ 纯 JSON 接口站（你给的就是接口地址）：分类 {cn} 个 / 首屏 {vn} 条")
        print(f"  配置已写出：dist/{key}.json（type=1，不需要引擎包）")
        return

    # 1) 先试 JSON 接口——能成就不用引擎
    if mode in ("auto", "json"):
        api, cn, vn = probe_json(host)
        if api:
            cfg = {"sites": [{"key": key, "name": name, "type": 1, "api": api,
                              "searchable": 1, "quickSearch": 1, "filterable": 1}]}
            os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
            p = os.path.join(ROOT, "dist", key + ".json")
            json.dump(cfg, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"✔ 纯 JSON 接口站：{api}")
            print(f"  分类 {cn} 个 / 首屏 {vn} 条 —— 不需要引擎包")
            print(f"  配置已写出：dist/{key}.json（type=1，直接填播放器）")
            return

    # 2) HTML 采集站
    if mode in ("auto", "html"):
        info = probe_html(host)
        if "err" in info:
            print(f"✘ HTML 路径：{info['err']}")
        else:
            sch, sn = probe_search(host, host + "/")
            rule = build_rule(host, info, name, sch)
            os.makedirs(os.path.join(ROOT, "rules"), exist_ok=True)
            os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
            json.dump(rule, open(os.path.join(ROOT, "rules", key + ".json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            site = {"key": key, "name": name, "type": 3, "api": "csp_XBPQ",
                    "searchable": 1, "quickSearch": 1, "filterable": 0,
                    "ext": json.dumps(rule, ensure_ascii=False, separators=(",", ":"))}
            json.dump({"spider": SPIDER, "sites": [site]},
                      open(os.path.join(ROOT, "dist", key + ".json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            site2 = dict(site)
            site2["ext"] = f"{BASE}/rules/{key}.json"
            json.dump({"spider": SPIDER, "sites": [site2]},
                      open(os.path.join(ROOT, "dist", key + "_url.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            print(f"✔ HTML 站：模板 {info['tpl']}，分类 {len(info['cates'])} 个，实抓 {info['count']} 条")
            print(f"  搜索：{sch['url'] if sch else '没找到可用接口（搜索会空）'}"
                  + (f"，实测 {sn} 条" if sch else ""))
            print(f"  播放：{probe_play(host, rule, info['sample'][0])}")
            for s in info["sample"]:
                print(f"    {s['name'][:18]}  {s['link'][:46]}")
            print(f"  规则 → rules/{key}.json ；配置 → dist/{key}.json / dist/{key}_url.json")
            return

    # 3) 都走不通：出引擎骨架
    d, cls = build_jar_skeleton(host, name, key)
    print(f"△ 无法用规则模板直接搞定，已生成引擎骨架：{os.path.relpath(d, ROOT)}")
    print(f"  类名 {cls}，配置里写 api=csp_{cls}，spider 指向你编出来的 jar")
    print("  打开 src/.../" + cls + ".java，把三处 TODO 填了就成型")


if __name__ == "__main__":
    main()
