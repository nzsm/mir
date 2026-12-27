package com.github.catvod.spider;

import android.content.Context;
import com.github.catvod.crawler.Spider;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.crypto.Cipher;
import javax.crypto.spec.IvParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/**
 * 麻雀 mqtv —— 自建引擎包（不加密、不依赖任何外部 jar）
 *
 * 算法与站点前端一致：
 *   token = urlencode( base64( xor( base64( json(pageid) ), KEY ) ) )
 *   pageid 每次打开页面都不同，所以 token 只能现场算
 *   播放地址 = base64密文 用 md5(seed+"lemon") 派生 iv/key 做 AES-CBC 解密
 *
 * 域名不写死：配置里 ext 填 https://新域名 即可换站，不用重编包；
 * ext 也可以填 JSON：{"host":"https://xxx"}
 */
public class Mqtv extends Spider {

    private static final String DEFAULT_HOST = "https://www.mqtv.fun";
    private static final String XOR_KEY = "Mcxos@mucho!nmme";
    private static final String AES_SALT = "lemon";
    private static final String UA =
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36";

    private static final Pattern RE_PAGEID = Pattern.compile("window\\.pageid\\s?=\\s?'(.*?)';", Pattern.DOTALL);
    private static final Pattern RE_META_CHARSET =
            Pattern.compile("<\\s*meta[^>]*charset\\s*=\\s*\"UTF-8\"[^>]*id\\s*=\\s*\"?now_([^\"\\s>]*)\"?", Pattern.CASE_INSENSITIVE);
    private static final Pattern RE_META_VIEWPORT =
            Pattern.compile("<\\s*meta[^>]*name\\s*=\\s*\"?viewport\"?[^>]*id\\s*=\\s*\"?now_([^\"\\s>]*)\"", Pattern.CASE_INSENSITIVE);
    private static final Pattern RE_JM_URL =
            Pattern.compile("\"url\"\\s*:\\s*\"([^\"]*)\"", Pattern.CASE_INSENSITIVE);

    private String host = DEFAULT_HOST;

    // ------------------------------------------------------------------ 初始化
    @Override
    public void init(Context context, String ext) {
        String e = ext == null ? "" : ext.trim();
        if (e.length() > 0) {
            if (e.startsWith("{")) {
                Object root = MiniJson.parse(e);
                if (root instanceof Map) {
                    Object h = ((Map<?, ?>) root).get("host");
                    if (h instanceof String && ((String) h).startsWith("http")) host = (String) h;
                }
            } else if (e.startsWith("http")) {
                host = e;
            }
        }
        while (host.endsWith("/")) host = host.substring(0, host.length() - 1);
    }

    // ------------------------------------------------------------------ 分类
    @Override
    public String homeContent(boolean filter) {
        return "{\"class\":["
                + "{\"type_id\":\"/type/movie\",\"type_name\":\"电影\"},"
                + "{\"type_id\":\"/type/tv\",\"type_name\":\"电视剧\"},"
                + "{\"type_id\":\"/type/va\",\"type_name\":\"综艺\"},"
                + "{\"type_id\":\"/type/ct\",\"type_name\":\"动漫\"}]}";
    }

    @Override
    public String homeVideoContent() {
        try {
            String url = host + "/libs/VodList.api.php?home=index&token=" + token("/", "");
            Object root = MiniJson.parse(http(url, host + "/"));
            Object data = MiniJson.path(root, "data");
            StringBuilder sb = new StringBuilder();
            Object movie = MiniJson.path(data, "movie");
            if (movie instanceof List) {
                for (Object block : (List<?>) movie) {
                    appendVods(sb, MiniJson.path(block, "show"));
                }
            }
            return "{\"list\":[" + sb + "]}";
        } catch (Exception e) {
            return "{\"list\":[]}";
        }
    }

    @Override
    public String categoryContent(String tid, String pg, boolean filter, HashMap<String, String> extend) {
        try {
            String type = tid.split("/", 3)[2];
            String url = host + "/libs/VodList.api.php?type=" + type
                    + "&rank=rankhot&cat=&year=&area=&page=" + pg + "&token=" + token(tid, "/");
            Object root = MiniJson.parse(http(url, host + "/"));
            StringBuilder sb = new StringBuilder();
            appendVods(sb, MiniJson.path(root, "data"));
            return "{\"list\":[" + sb + "],\"page\":" + pg + ",\"pagecount\":9999,\"limit\":20,\"total\":999999}";
        } catch (Exception e) {
            return "{\"list\":[],\"page\":" + pg + "}";
        }
    }

    // ------------------------------------------------------------------ 搜索
    @Override
    public String searchContent(String key, boolean quick) {
        try {
            String encKey = URLEncoder.encode(key, "UTF-8");
            String path = "/search/" + encKey;
            String url = host + "/libs/VodList.api.php?search=" + encKey + "&token=" + token(path, "/");
            Object root = MiniJson.parse(http(url, host + "/" + encKey));
            Object data = MiniJson.path(root, "data");
            // 搜索结果的 data 是加密串
            if (data instanceof String) {
                try {
                    data = decode((String) data);
                } catch (Exception ignore) {
                }
            }
            StringBuilder sb = new StringBuilder();
            Object all = MiniJson.path(data, "vod_all");
            if (all instanceof List) {
                for (Object item : (List<?>) all) {
                    if (item instanceof Map) appendVods(sb, MiniJson.path(item, "show"));
                }
            }
            return "{\"list\":[" + sb + "]}";
        } catch (Exception e) {
            return "{\"list\":[]}";
        }
    }

    // ------------------------------------------------------------------ 详情
    @Override
    public String detailContent(List<String> ids) {
        try {
            String id = ids.get(0);
            String[] seg = id.split("/", 4);
            String realId = seg.length > 3 ? seg[3] : id;
            String url = host + "/libs/VodInfo.api.php?type=ct&id=" + realId + "&token=" + token(id, "/");
            Object root = MiniJson.parse(http(url, host + "/"));
            Object data = MiniJson.path(root, "data");
            if (!(data instanceof Map)) return "{\"list\":[]}";

            // 解析接口列表（playapi）
            StringBuilder parses = new StringBuilder();
            Object playapi = MiniJson.path(data, "playapi");
            if (playapi instanceof List) {
                for (Object o : (List<?>) playapi) {
                    Object u = MiniJson.path(o, "url");
                    if (u instanceof String && ((String) u).length() > 0) {
                        String s = (String) u;
                        if (s.startsWith("//")) s = "https:" + s;
                        if (parses.length() > 0) parses.append(",");
                        parses.append(s);
                    }
                }
            }

            // 线路与剧集
            StringBuilder from = new StringBuilder();
            StringBuilder playUrl = new StringBuilder();
            Object playinfo = MiniJson.path(data, "playinfo");
            if (playinfo instanceof List) {
                for (Object line : (List<?>) playinfo) {
                    Object site = MiniJson.path(line, "cnsite");
                    Object player = MiniJson.path(line, "player");
                    if (!(player instanceof List) || ((List<?>) player).isEmpty()) continue;
                    StringBuilder eps = new StringBuilder();
                    for (Object ep : (List<?>) player) {
                        Object no = MiniJson.path(ep, "no");
                        Object u = MiniJson.path(ep, "url");
                        if (u == null) continue;
                        if (eps.length() > 0) eps.append("#");
                        eps.append(no == null ? "" : String.valueOf(no)).append("$").append(u)
                                .append("@").append(parses);
                    }
                    if (eps.length() == 0) continue;
                    if (from.length() > 0) {
                        from.append("$$$");
                        playUrl.append("$$$");
                    }
                    from.append(site == null ? "线路" : String.valueOf(site));
                    playUrl.append(eps);
                }
            }

            String title = str(MiniJson.path(data, "title"));
            String img = str(MiniJson.path(data, "img"));
            String remark = str(MiniJson.path(data, "remark"));
            String year = str(MiniJson.path(data, "year"));
            String area = str(MiniJson.path(data, "area"));
            String actor = str(MiniJson.path(data, "actor"));
            String director = str(MiniJson.path(data, "director"));
            String content = str(MiniJson.path(data, "content"));

            StringBuilder v = new StringBuilder();
            v.append("{\"vod_id\":\"").append(esc(id)).append("\"")
                    .append(",\"vod_name\":\"").append(esc(title)).append("\"")
                    .append(",\"vod_pic\":\"").append(esc(img)).append("\"")
                    .append(",\"vod_remarks\":\"").append(esc(remark)).append("\"")
                    .append(",\"vod_year\":\"").append(esc(year)).append("\"")
                    .append(",\"vod_area\":\"").append(esc(area)).append("\"")
                    .append(",\"vod_actor\":\"").append(esc(actor)).append("\"")
                    .append(",\"vod_director\":\"").append(esc(director)).append("\"")
                    .append(",\"vod_content\":\"").append(esc(content)).append("\"")
                    .append(",\"vod_play_from\":\"").append(esc(from.toString())).append("\"")
                    .append(",\"vod_play_url\":\"").append(esc(playUrl.toString())).append("\"}");
            return "{\"list\":[" + v + "]}";
        } catch (Exception e) {
            return "{\"list\":[]}";
        }
    }

    // ------------------------------------------------------------------ 播放
    @Override
    public String playerContent(String flag, String id, List<String> vipFlags) {
        String url = "";
        try {
            int at = id.indexOf('@');
            String raw = at >= 0 ? id.substring(0, at) : id;
            String parsesStr = at >= 0 ? id.substring(at + 1) : "";
            for (String parse : parsesStr.split(",")) {
                if (!parse.startsWith("http")) continue;
                try {
                    String html = http(parse + raw, host + "/");
                    Matcher mc = RE_META_CHARSET.matcher(html);
                    Matcher mv = RE_META_VIEWPORT.matcher(html);
                    Matcher mj = RE_JM_URL.matcher(html);
                    if (!mc.find() || !mv.find() || !mj.find()) continue;
                    String plain = decrypt(mj.group(1), mv.group(1), mc.group(1));
                    if (plain != null && plain.startsWith("http")) {
                        url = plain;
                        break;
                    }
                } catch (Exception ignore) {
                }
            }
        } catch (Exception ignore) {
        }
        if (url.length() == 0) {
            // 解不出来就退回让播放器自己嗅探，不弹任何提示
            return "{\"parse\":1,\"jx\":0,\"url\":\"" + esc(id) + "\",\"header\":{}}";
        }
        return "{\"parse\":0,\"jx\":0,\"url\":\"" + esc(url) + "\",\"header\":{\"User-Agent\":\"" + esc(UA) + "\",\"Referer\":\""
                + esc(host + "/") + "\"}}";
    }

    // ------------------------------------------------------------------ 内部实现
    /** 现场算 token：先抓页面拿 pageid，再编码 */
    private String token(String path, String refPath) throws Exception {
        String referer = refPath == null || refPath.length() == 0 ? host + "/" : host + refPath;
        String html = http(host + path, referer);
        Matcher m = RE_PAGEID.matcher(html);
        if (!m.find()) return encode(null);
        return encode(m.group(1));
    }

    /** json(pageid) → base64 → 逐字符 XOR → base64 → urlencode */
    private String encode(String data) throws Exception {
        String jsonStr = data == null ? "null" : "\"" + data + "\"";
        String b64 = b64e(jsonStr.getBytes("UTF-8"));
        char[] k = XOR_KEY.toCharArray();
        StringBuilder x = new StringBuilder(b64.length());
        for (int i = 0; i < b64.length(); i++) {
            x.append((char) (b64.charAt(i) ^ k[i % k.length]));
        }
        String out = b64e(x.toString().getBytes("UTF-8"));
        return URLEncoder.encode(out, "UTF-8");
    }

    /** 逆过程：urlencode 已由调用方处理，这里只做 base64 → XOR → base64 → JSON */
    private Object decode(String s) throws Exception {
        byte[] step1 = b64d(pad(s));
        String step1Str = new String(step1, "UTF-8");
        char[] k = XOR_KEY.toCharArray();
        StringBuilder x = new StringBuilder(step1Str.length());
        for (int i = 0; i < step1Str.length(); i++) {
            x.append((char) (step1Str.charAt(i) ^ k[i % k.length]));
        }
        byte[] step2 = b64d(pad(x.toString()));
        return MiniJson.parse(new String(step2, "UTF-8"));
    }

    /** 播放页：从两个 meta 的 id 拼 seed，md5(seed+lemon) 派生 iv/key 解密 */
    private String decrypt(String encrypted, String viewportId, String charsetId) throws Exception {
        char[] ids = charsetId.toCharArray();
        char[] texts = viewportId.toCharArray();
        // 按 id 数字排序后拼接对应字符
        int n = ids.length;
        int[] order = new int[n];          // 手写排序，不引 Comparator，dex 不依赖 desugar
        for (int i = 0; i < n; i++) order[i] = i;
        for (int i = 0; i < n - 1; i++) {
            for (int j = i + 1; j < n; j++) {
                int ia = Character.isDigit(ids[order[i]]) ? ids[order[i]] - '0' : 0;
                int ib = Character.isDigit(ids[order[j]]) ? ids[order[j]] - '0' : 0;
                if (ib < ia) {
                    int t = order[i];
                    order[i] = order[j];
                    order[j] = t;
                }
            }
        }
        StringBuilder seed = new StringBuilder();
        for (int idx : order) {
            if (idx < texts.length) seed.append(texts[idx]);
        }
        String digest = md5hex(seed.toString() + AES_SALT);
        byte[] key = digest.substring(16).getBytes("UTF-8");
        byte[] iv = digest.substring(0, 16).getBytes("UTF-8");
        Cipher cipher = Cipher.getInstance("AES/CBC/PKCS5Padding");
        cipher.init(Cipher.DECRYPT_MODE, new SecretKeySpec(key, "AES"), new IvParameterSpec(iv));
        byte[] plain = cipher.doFinal(b64d(pad(encrypted)));
        return new String(plain, "UTF-8");
    }

    /** 取页面文本 */
    private String http(String url, String referer) throws Exception {
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(url).openConnection();
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(15000);
            conn.setInstanceFollowRedirects(true);
            conn.setRequestProperty("User-Agent", UA);
            conn.setRequestProperty("Accept", "text/html,application/json,*/*");
            conn.setRequestProperty("Accept-Language", "zh-CN,zh;q=0.9");
            if (referer != null && referer.length() > 0) conn.setRequestProperty("Referer", referer);
            int code = conn.getResponseCode();
            InputStream in = code >= 400 ? conn.getErrorStream() : conn.getInputStream();
            if (in == null) return "";
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int r;
            while ((r = in.read(buf)) > 0) bos.write(buf, 0, r);
            in.close();
            return new String(bos.toByteArray(), "UTF-8");
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private void appendVods(StringBuilder sb, Object arr) {
        if (!(arr instanceof List)) return;
        for (Object o : (List<?>) arr) {
            if (!(o instanceof Map)) continue;
            String vodId = str(MiniJson.path(o, "url"));
            String name = str(MiniJson.path(o, "title"));
            if (name.length() == 0) continue;
            if (sb.length() > 0) sb.append(",");
            sb.append("{\"vod_id\":\"").append(esc(vodId)).append("\"")
                    .append(",\"vod_name\":\"").append(esc(name)).append("\"")
                    .append(",\"vod_pic\":\"").append(esc(str(MiniJson.path(o, "img")))).append("\"")
                    .append(",\"vod_remarks\":\"").append(esc(str(MiniJson.path(o, "remark")))).append("\"}");
        }
    }

    // ------------------------------------------------------------------ 基础工具
    private static final char[] B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/".toCharArray();

    /** 自实现 base64，避开 Android API 26 才有的 java.util.Base64 */
    private static String b64e(byte[] in) {
        StringBuilder sb = new StringBuilder();
        int i = 0;
        while (i + 2 < in.length) {
            int v = ((in[i] & 0xFF) << 16) | ((in[i + 1] & 0xFF) << 8) | (in[i + 2] & 0xFF);
            sb.append(B64[(v >> 18) & 63]).append(B64[(v >> 12) & 63])
                    .append(B64[(v >> 6) & 63]).append(B64[v & 63]);
            i += 3;
        }
        int rest = in.length - i;
        if (rest == 1) {
            int v = (in[i] & 0xFF) << 16;
            sb.append(B64[(v >> 18) & 63]).append(B64[(v >> 12) & 63]).append("==");
        } else if (rest == 2) {
            int v = ((in[i] & 0xFF) << 16) | ((in[i + 1] & 0xFF) << 8);
            sb.append(B64[(v >> 18) & 63]).append(B64[(v >> 12) & 63])
                    .append(B64[(v >> 6) & 63]).append("=");
        }
        return sb.toString();
    }

    private static byte[] b64d(String s) {
        StringBuilder clean = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '=' || c == '\n' || c == '\r') continue;
            if (c == '-') clean.append('+');
            else if (c == '_') clean.append('/');
            else clean.append(c);
        }
        int len = clean.length();
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        int i = 0;
        while (i + 3 < len) {
            int v = (idx(clean.charAt(i)) << 18) | (idx(clean.charAt(i + 1)) << 12)
                    | (idx(clean.charAt(i + 2)) << 6) | idx(clean.charAt(i + 3));
            out.write((v >> 16) & 0xFF);
            out.write((v >> 8) & 0xFF);
            out.write(v & 0xFF);
            i += 4;
        }
        int rest = len - i;
        if (rest == 2) {
            int v = (idx(clean.charAt(i)) << 18) | (idx(clean.charAt(i + 1)) << 12);
            out.write((v >> 16) & 0xFF);
        } else if (rest == 3) {
            int v = (idx(clean.charAt(i)) << 18) | (idx(clean.charAt(i + 1)) << 12)
                    | (idx(clean.charAt(i + 2)) << 6);
            out.write((v >> 16) & 0xFF);
            out.write((v >> 8) & 0xFF);
        }
        return out.toByteArray();
    }

    private static int idx(char c) {
        if (c >= 'A' && c <= 'Z') return c - 'A';
        if (c >= 'a' && c <= 'z') return c - 'a' + 26;
        if (c >= '0' && c <= '9') return c - '0' + 52;
        if (c == '+') return 62;
        if (c == '/') return 63;
        return 0;
    }

    /** 补足到 4 的倍数（Python 侧也是这么补的） */
    private static String pad(String s) {
        int m = s.length() % 4;
        if (m == 0) return s;
        StringBuilder sb = new StringBuilder(s);
        for (int i = 0; i < 4 - m; i++) sb.append('=');
        return sb.toString();
    }

    private static String md5hex(String s) {
        try {
            MessageDigest md = MessageDigest.getInstance("MD5");
            byte[] d = md.digest(s.getBytes("UTF-8"));
            StringBuilder sb = new StringBuilder();
            for (byte b : d) sb.append(String.format("%02x", b));
            return sb.toString();
        } catch (Exception e) {
            return "";
        }
    }

    private static String str(Object o) {
        return o == null ? "" : (o instanceof String ? (String) o : String.valueOf(o));
    }

    /** JSON 字符串转义 */
    private static String esc(String s) {
        if (s == null) return "";
        StringBuilder sb = new StringBuilder(s.length() + 8);
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"':
                    sb.append("\\\"");
                    break;
                case '\\':
                    sb.append("\\\\");
                    break;
                case '\n':
                    sb.append("\\n");
                    break;
                case '\r':
                    sb.append("\\r");
                    break;
                case '\t':
                    sb.append("\\t");
                    break;
                default:
                    if (c < 0x20) sb.append(String.format("\\u%04x", (int) c));
                    else sb.append(c);
            }
        }
        return sb.toString();
    }

    // ------------------------------------------------------------------ 迷你 JSON
    /** 只为了解析站点返回的 JSON，不引入 org.json 依赖 */
    static class MiniJson {
        private final String s;
        private int i;

        private MiniJson(String s) {
            this.s = s;
            this.i = 0;
        }

        static Object parse(String text) {
            if (text == null) return null;
            MiniJson p = new MiniJson(text);
            try {
                p.ws();
                return p.value();
            } catch (Exception e) {
                return null;
            }
        }

        /** 按 key 逐层取值 */
        static Object path(Object root, String... keys) {
            Object cur = root;
            for (String k : keys) {
                if (cur instanceof Map) cur = ((Map<?, ?>) cur).get(k);
                else return null;
            }
            return cur;
        }

        private void ws() {
            while (i < s.length()) {
                char c = s.charAt(i);
                if (c == ' ' || c == '\n' || c == '\r' || c == '\t') i++;
                else break;
            }
        }

        private Object value() {
            ws();
            if (i >= s.length()) return null;
            char c = s.charAt(i);
            if (c == '{') return obj();
            if (c == '[') return arr();
            if (c == '"') return str();
            if (c == 't' && s.startsWith("true", i)) {
                i += 4;
                return Boolean.TRUE;
            }
            if (c == 'f' && s.startsWith("false", i)) {
                i += 5;
                return Boolean.FALSE;
            }
            if (c == 'n' && s.startsWith("null", i)) {
                i += 4;
                return null;
            }
            return num();
        }

        private Map<String, Object> obj() {
            Map<String, Object> m = new HashMap<String, Object>();
            i++; // {
            ws();
            if (i < s.length() && s.charAt(i) == '}') {
                i++;
                return m;
            }
            while (i < s.length()) {
                ws();
                String k = str();
                ws();
                if (i < s.length() && s.charAt(i) == ':') i++;
                m.put(k, value());
                ws();
                if (i < s.length() && s.charAt(i) == ',') {
                    i++;
                    continue;
                }
                if (i < s.length() && s.charAt(i) == '}') {
                    i++;
                    break;
                }
                break;
            }
            return m;
        }

        private List<Object> arr() {
            List<Object> l = new ArrayList<Object>();
            i++; // [
            ws();
            if (i < s.length() && s.charAt(i) == ']') {
                i++;
                return l;
            }
            while (i < s.length()) {
                l.add(value());
                ws();
                if (i < s.length() && s.charAt(i) == ',') {
                    i++;
                    continue;
                }
                if (i < s.length() && s.charAt(i) == ']') {
                    i++;
                    break;
                }
                break;
            }
            return l;
        }

        private String str() {
            ws();
            if (i >= s.length()) return "";
            if (s.charAt(i) != '"') return "";
            i++;
            StringBuilder sb = new StringBuilder();
            while (i < s.length()) {
                char c = s.charAt(i++);
                if (c == '"') break;
                if (c == '\\') {
                    if (i >= s.length()) break;
                    char e = s.charAt(i++);
                    switch (e) {
                        case 'n':
                            sb.append('\n');
                            break;
                        case 'r':
                            sb.append('\r');
                            break;
                        case 't':
                            sb.append('\t');
                            break;
                        case 'b':
                            sb.append('\b');
                            break;
                        case 'f':
                            sb.append('\f');
                            break;
                        case 'u':
                            if (i + 4 <= s.length()) {
                                try {
                                    sb.append((char) Integer.parseInt(s.substring(i, i + 4), 16));
                                } catch (Exception ex) {
                                    sb.append('?');
                                }
                                i += 4;
                            }
                            break;
                        default:
                            sb.append(e);
                    }
                } else sb.append(c);
            }
            return sb.toString();
        }

        private Object num() {
            int start = i;
            while (i < s.length()) {
                char c = s.charAt(i);
                if (c == '-' || c == '+' || c == '.' || c == 'e' || c == 'E' || (c >= '0' && c <= '9')) i++;
                else break;
            }
            String t = s.substring(start, i);
            if (t.length() == 0) {
                i++;
                return null;
            }
            try {
                if (t.indexOf('.') < 0 && t.indexOf('e') < 0 && t.indexOf('E') < 0) return Long.valueOf(t);
                return Double.valueOf(t);
            } catch (Exception e) {
                return t;
            }
        }
    }
}
