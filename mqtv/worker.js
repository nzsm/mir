/**
 * 麻雀（mqtv）中转 Worker
 * ------------------------------------------------------------
 * 作用：把 www.mqtv.fun 那套「先取 pageid、再算 token、再解 AES」的私有逻辑，
 *      包成一个标准苹果CMS JSON 接口，任何播放器（TVBox/NZ 等）都能直接填。
 *
 * 为什么必须中转：站点的数据接口要一个几分钟就过期的 token，
 * token 由页面里的 window.pageid 加密而来，播放地址还要 AES 解密，
 * 播放器本身算不了这些，只能由这里代算。
 *
 * 对外接口（标准苹果CMS V10 格式）：
 *   /api.php/provide/vod/?ac=list                        → 分类
 *   /api.php/provide/vod/?ac=detail&t=movie&pg=1         → 列表
 *   /api.php/provide/vod/?ac=detail&wd=仙逆               → 搜索
 *   /api.php/provide/vod/?ac=detail&ids=/play/ct/25660   → 详情
 *   /play?raw=xxx&api=https://player.mcue.cc/fun/?url=   → 302 到真实 m3u8
 */

const HOST = "https://www.mqtv.fun";     // 站点的真实域名（mqtv.cc / mqtv.one 是发布页，会跳到这）
const KEY = "Mcxos@mucho!nmme";          // token 的异或密钥（站点前端硬编码）
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36";

/* ---------------- base64 / 编码小工具 ---------------- */

function b64encode(bytes) {                       // Uint8Array → base64
  let s = "";
  for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
  return btoa(s);
}

function b64decode(str) {                         // base64 → Uint8Array
  const bin = atob(str);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function utf8(str) { return new TextEncoder().encode(str); }
function fromUtf8(bytes) { return new TextDecoder("utf-8").decode(bytes); }

/** Python 的 quote_plus：空格→+，其余按 urlencode（base64 只会涉及 + / =） */
function quotePlus(s) {
  return encodeURIComponent(s)
    .replace(/%20/g, "+")
    .replace(/[!'()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase());
}

/* ---------------- token 算法 ---------------- */

/** 字符串按位异或（key 循环），字符码都 <128，逐字节即等价 */
function xorBytes(bytes) {
  const out = new Uint8Array(bytes.length);
  for (let i = 0; i < bytes.length; i++) {
    out[i] = bytes[i] ^ KEY.charCodeAt(i % KEY.length);
  }
  return out;
}

/** pageid → token：base64(json(pageid)) → xor → base64 → urlencode */
function encodeToken(pageid) {
  const json = JSON.stringify(pageid);           // 例如 "\"383cmf...PB\""
  const step1 = b64encode(utf8(json));           // base64 字符串
  const step2 = xorBytes(utf8(step1));           // 异或后的字节
  const step3 = b64encode(step2);                // 再 base64
  return quotePlus(step3);
}

/** token 反解（搜索接口的 data 用的是同一套） */
function decodeData(encoded) {
  let s = encoded;
  while (s.length % 4) s += "=";
  const step1 = fromUtf8(b64decode(s));          // "base64-xor-base64"
  const step2 = fromUtf8(xorBytes(utf8(step1))); // 还原成 base64
  let t = step2;
  while (t.length % 4) t += "=";
  return JSON.parse(fromUtf8(b64decode(t)));
}

/* ---------------- md5（AES 派生 key 用） ---------------- */

function md5hex(str) {
  const bytes = utf8(str);
  const add = (a, b) => (a + b) | 0;
  const rol = (n, c) => (n << c) | (n >>> (32 - c));
  const cmn = (q, a, b, x, s, t) => add(rol(add(add(a, q), add(x, t)), s), b);
  const ff = (a, b, c, d, x, s, t) => cmn((b & c) | (~b & d), a, b, x, s, t);
  const gg = (a, b, c, d, x, s, t) => cmn((b & d) | (c & ~d), a, b, x, s, t);
  const hh = (a, b, c, d, x, s, t) => cmn(b ^ c ^ d, a, b, x, s, t);
  const ii = (a, b, c, d, x, s, t) => cmn(c ^ (b | ~d), a, b, x, s, t);

  const len = bytes.length;
  const bitLen = len * 8;
  const withPad = new Uint8Array((((len + 8) >> 6) + 1) << 6);
  withPad.set(bytes);
  withPad[len] = 0x80;
  new DataView(withPad.buffer).setUint32(withPad.length - 8, bitLen >>> 0, true);
  new DataView(withPad.buffer).setUint32(withPad.length - 4, Math.floor(bitLen / 4294967296), true);

  let a = 0x67452301, b = 0xefcdab89, c = 0x98badcfe, d = 0x10325476;
  const words = new Int32Array(withPad.length >> 2);
  for (let i = 0; i < withPad.length; i++) words[i >> 2] |= withPad[i] << ((i % 4) << 3);

  for (let i = 0; i < words.length; i += 16) {
    const oa = a, ob = b, oc = c, od = d;
    a = ff(a, b, c, d, words[i + 0], 7, -680876936);   d = ff(d, a, b, c, words[i + 1], 12, -389564586);
    c = ff(c, d, a, b, words[i + 2], 17, 606105819);   b = ff(b, c, d, a, words[i + 3], 22, -1044525330);
    a = ff(a, b, c, d, words[i + 4], 7, -176418897);   d = ff(d, a, b, c, words[i + 5], 12, 1200080426);
    c = ff(c, d, a, b, words[i + 6], 17, -1473231341); b = ff(b, c, d, a, words[i + 7], 22, -45705983);
    a = ff(a, b, c, d, words[i + 8], 7, 1770035416);   d = ff(d, a, b, c, words[i + 9], 12, -1958414417);
    c = ff(c, d, a, b, words[i + 10], 17, -42063);     b = ff(b, c, d, a, words[i + 11], 22, -1990404162);
    a = ff(a, b, c, d, words[i + 12], 7, 1804603682);  d = ff(d, a, b, c, words[i + 13], 12, -40341101);
    c = ff(c, d, a, b, words[i + 14], 17, -1502002290);b = ff(b, c, d, a, words[i + 15], 22, 1236535329);

    a = gg(a, b, c, d, words[i + 1], 5, -165796510);   d = gg(d, a, b, c, words[i + 6], 9, -1069501632);
    c = gg(c, d, a, b, words[i + 11], 14, 643717713);  b = gg(b, c, d, a, words[i + 0], 20, -373897302);
    a = gg(a, b, c, d, words[i + 5], 5, -701558691);   d = gg(d, a, b, c, words[i + 10], 9, 38016083);
    c = gg(c, d, a, b, words[i + 15], 14, -660478335); b = gg(b, c, d, a, words[i + 4], 20, -405537848);
    a = gg(a, b, c, d, words[i + 9], 5, 568446438);    d = gg(d, a, b, c, words[i + 14], 9, -1019803690);
    c = gg(c, d, a, b, words[i + 3], 14, -187363961);  b = gg(b, c, d, a, words[i + 8], 20, 1163531501);
    a = gg(a, b, c, d, words[i + 13], 5, -1444681467); d = gg(d, a, b, c, words[i + 2], 9, -51403784);
    c = gg(c, d, a, b, words[i + 7], 14, 1735328473);  b = gg(b, c, d, a, words[i + 12], 20, -1926607734);

    a = hh(a, b, c, d, words[i + 5], 4, -378558);      d = hh(d, a, b, c, words[i + 8], 11, -2022574463);
    c = hh(c, d, a, b, words[i + 11], 16, 1839030562); b = hh(b, c, d, a, words[i + 14], 23, -35309556);
    a = hh(a, b, c, d, words[i + 1], 4, -1530992060);  d = hh(d, a, b, c, words[i + 4], 11, 1272893353);
    c = hh(c, d, a, b, words[i + 7], 16, -155497632);  b = hh(b, c, d, a, words[i + 10], 23, -1094730640);
    a = hh(a, b, c, d, words[i + 13], 4, 681279174);   d = hh(d, a, b, c, words[i + 0], 11, -358537222);
    c = hh(c, d, a, b, words[i + 3], 16, -722521979);  b = hh(b, c, d, a, words[i + 6], 23, 76029189);
    a = hh(a, b, c, d, words[i + 9], 4, -640364487);   d = hh(d, a, b, c, words[i + 12], 11, -421815835);
    c = hh(c, d, a, b, words[i + 15], 16, 530742520);  b = hh(b, c, d, a, words[i + 2], 23, -995338651);

    a = ii(a, b, c, d, words[i + 0], 6, -198630844);   d = ii(d, a, b, c, words[i + 7], 10, 1126891415);
    c = ii(c, d, a, b, words[i + 14], 15, -1416354905);b = ii(b, c, d, a, words[i + 5], 21, -57434055);
    a = ii(a, b, c, d, words[i + 12], 6, 1700485571);  d = ii(d, a, b, c, words[i + 3], 10, -1894986606);
    c = ii(c, d, a, b, words[i + 10], 15, -1051523);   b = ii(b, c, d, a, words[i + 1], 21, -2054922799);
    a = ii(a, b, c, d, words[i + 8], 6, 1873313359);   d = ii(d, a, b, c, words[i + 15], 10, -30611744);
    c = ii(c, d, a, b, words[i + 6], 15, -1560198380); b = ii(b, c, d, a, words[i + 13], 21, 1309151649);
    a = ii(a, b, c, d, words[i + 4], 6, -145523070);   d = ii(d, a, b, c, words[i + 11], 10, -1120210379);
    c = ii(c, d, a, b, words[i + 2], 15, 718787259);   b = ii(b, c, d, a, words[i + 9], 21, -343485551);

    a = add(a, oa); b = add(b, ob); c = add(c, oc); d = add(d, od);
  }
  const hex = (n) => {
    let s = "";
    for (let i = 0; i < 4; i++) s += ((n >> (i * 8)) & 0xff).toString(16).padStart(2, "0");
    return s;
  };
  return hex(a) + hex(b) + hex(c) + hex(d);
}

/* ---------------- 与站点通信 ---------------- */

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function fetchText(url, referer, retry = 1) {
  const headers = {
    "user-agent": UA,
    "accept-language": "zh-CN,zh;q=0.9",
    "sec-fetch-site": "same-origin",
  };
  if (referer) headers.referer = referer;
  for (let i = 0; i <= retry; i++) {
    try {
      const r = await fetch(url, { headers, redirect: "follow" });
      if (r.ok) return await r.text();
      if (r.status >= 500 && i < retry) { await sleep(400); continue; }
      throw new Error("HTTP " + r.status);
    } catch (e) {
      if (i === retry) throw e;
      await sleep(400);
    }
  }
}

/** 取某个页面的 pageid，再算成 token */
async function token(path = "/", retry = 1) {
  const referer = path === "/" ? HOST + "/" : HOST + "/";
  const html = await fetchText(HOST + path, referer, retry);
  const m = html.match(/window\.pageid\s?=\s?'(.*?)'/i);
  if (!m) throw new Error("pageid 没取到（站点结构可能变了）");
  return encodeToken(m[1]);
}

/** 调站点 api：会自动带 referer、自动带 token */
async function callApi(path, query, retry = 1) {
  const t = await token(path, retry);
  const url = `${HOST}/libs/${query}&token=${t}`;
  return JSON.parse(await fetchText(url, HOST + path, retry));
}

/* ---------------- 数据结构转换 ---------------- */

const CLASSES = [
  { type_id: "movie", type_name: "电影" },
  { type_id: "tv", type_name: "电视剧" },
  { type_id: "va", type_name: "综艺" },
  { type_id: "ct", type_name: "动漫" },
];

/** 站点返回的条目 → 标准 list 项 */
function toVod(it) {
  return {
    vod_id: it.url || "",
    vod_name: it.title || "",
    vod_pic: it.img || "",
    vod_remarks: it.remark || it.score || "",
    vod_year: it.year || "",
  };
}

/** 把播放页里的 AES 密文解成真实地址 */
async function decryptPlay(html) {
  const charsetMeta = html.match(/<meta\s+charset="UTF-8"\s+id\s?=\s?"now_(.*?)"\s?>/i);
  const viewportMeta = html.match(/<meta\s+name\s?=\s?"viewport".*?id\s?=\s?"now_(.*?)">/i);
  const cipher = html.match(/"url"\s?:\s?"(.*?)",/i);
  if (!charsetMeta || !viewportMeta || !cipher) return null;

  const ids = charsetMeta[1];
  const texts = viewportMeta[1];
  const pairs = [];
  for (let i = 0; i < ids.length; i++) pairs.push({ id: ids[i], text: texts[i] || "" });
  pairs.sort((a, b) => Number(a.id) - Number(b.id));
  const seed = pairs.map((p) => p.text).join("");

  const digest = md5hex(seed + "lemon");
  const keyBytes = utf8(digest.slice(16));   // 后 16 个 hex 字符 = 16 字节
  const iv = utf8(digest.slice(0, 16));      // 前 16 个 hex 字符 = 16 字节

  const key = await crypto.subtle.importKey("raw", keyBytes, { name: "AES-CBC" }, false, ["decrypt"]);
  const plain = await crypto.subtle.decrypt({ name: "AES-CBC", iv }, key, b64decode(cipher[1]));
  return fromUtf8(new Uint8Array(plain));
}

/* ---------------- 主逻辑 ---------------- */

async function handleList(ac, params, origin) {
  if (ac === "list") {
    return { class: CLASSES };
  }

  const t = params.get("t") || "movie";
  const pg = params.get("pg") || "1";
  const wd = params.get("wd");
  const ids = params.get("ids");

  /* —— 搜索 —— */
  if (wd) {
    const path = "/search/" + encodeURIComponent(wd);
    const raw = await callApi(path, "VodList.api.php?search=" + encodeURIComponent(wd));
    let data = raw.data;
    if (typeof data === "string") data = decodeData(data);      // 搜索结果是加密的
    const groups = data.vod_all || data.vod_list || [];
    const list = [];
    for (const g of groups) {
      if (g && Array.isArray(g.show)) list.push(...g.show.map(toVod));
    }
    return { list, page: 1, pagecount: 1, limit: list.length, total: list.length };
  }

  /* —— 详情 —— */
  if (ids) {
    const vid = ids;
    const parts = vid.split("/");                                 // /play/ct/25660
    const type = parts[2] || "ct";
    const id = parts[3] || "";
    const detail = await callApi(vid, `VodInfo.api.php?type=${type}&id=${id}`);
    const d = detail.data || {};

    // 解析接口（可能以 // 开头）
    const parsers = (d.playapi || [])
      .map((p) => (p && p.url ? (p.url.startsWith("//") ? "https:" + p.url : p.url) : null))
      .filter(Boolean);

    const froms = [];
    const plays = [];
    for (const line of d.playinfo || []) {
      const eps = [];
      for (const ep of line.player || []) {
        if (!ep || !ep.url) continue;
        const raw = encodeURIComponent(ep.url);
        const api = encodeURIComponent(parsers[0] || "");
        // 播放地址指向本 Worker，播放时再由 Worker 解密并 302 到真实 m3u8
        const u = `${origin}/play?raw=${raw}&api=${api}&type=${type}`;
        eps.push(`${ep.no || "正片"}$${u}`);
      }
      if (eps.length) {
        plays.push(eps.join("#"));
        froms.push(line.cnsite || "线路");
      }
    }

    return {
      list: [{
        vod_id: vid,
        vod_name: d.title || "",
        vod_pic: d.img || "",
        vod_remarks: d.remark || "",
        vod_year: d.year || "",
        vod_area: d.area || "",
        vod_actor: d.actor || "",
        vod_director: d.director || "",
        vod_content: d.cont || d.blurb || d.des || "",
        vod_play_from: froms.join("$$$"),
        vod_play_url: plays.join("$$$"),
      }],
    };
  }

  /* —— 列表 —— */
  const res = await callApi("/type/" + t, `VodList.api.php?type=${t}&rank=rankhot&cat=&year=&area=&page=${pg}`);
  const arr = Array.isArray(res.data) ? res.data : [];
  const list = arr.map(toVod);
  const p = Number(pg) || 1;
  return { list, page: p, pagecount: p + 1, limit: list.length, total: list.length * 99 };
}

async function handlePlay(url) {
  const raw = url.searchParams.get("raw") || "";
  const api = url.searchParams.get("api") || "";
  if (!raw || !api) return new Response("缺少 raw/api 参数", { status: 400 });

  const target = api + encodeURIComponent(raw);
  const html = await fetchText(target, HOST + "/");
  const real = await decryptPlay(html);
  if (!real) return new Response("解析失败（站点播放器结构可能变了）", { status: 502 });

  return Response.redirect(real, 302);
}

export default {
  async fetch(request) {
    const url = new URL(request.url);
    try {
      if (url.pathname === "/play") return await handlePlay(url);

      if (/\/api\.php\/provide\/vod\/?$/.test(url.pathname) || url.pathname === "/vod") {
        const ac = url.searchParams.get("ac") || "list";
        const data = await handleList(ac, url.searchParams, url.origin);
        return new Response(JSON.stringify(data), {
          headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
        });
      }

      if (url.pathname === "/" ) {
        return new Response(
          "麻雀中转在跑。接口地址：/api.php/provide/vod/?ac=list",
          { headers: { "content-type": "text/plain; charset=utf-8" } }
        );
      }

      return new Response("404", { status: 404 });
    } catch (e) {
      return new Response(JSON.stringify({ code: 0, msg: String(e && e.message || e) }), {
        status: 500,
        headers: { "content-type": "application/json; charset=utf-8" },
      });
    }
  },
};
