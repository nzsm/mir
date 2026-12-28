package com.github.catvod.spider;

import android.content.Context;
import com.github.catvod.crawler.Spider;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 企鹅体育（原 py 脚本 qie.py 的 Java 重写版，明文，可改）
 * 列表：https://live.qq.com/api/live/vlist?page_size=60&shortName={分类}&page={页}
 * 详情：https://m.live.qq.com/{room_id}  → 抓 "hls_url"
 */
public class Qie extends Spider {

    private static final String REFERER = "https://m.live.qq.com/";
    private static final String UA = "Mozilla/5.0 (Windows NT 10.0; WOW64) AppleWebKit/537.36 "
            + "(KHTML, like Gecko) Chrome/86.0.4240.198 Safari/537.36";
    private static final String[][] CATES = {
            {"全部", ""}, {"足球", "Football"}, {"篮球", "Basketball"}, {"NBA", "NBA"},
            {"台球", "Billiards"}, {"搏击", "Fight"}, {"网排", "Tennis"}, {"游戏", "Game"},
            {"其他", "Others"}, {"橄棒冰", "MLB"}
    };

    @Override
    public void init(Context ctx, String ext) {
    }

    @Override
    public String homeContent(boolean filter) {
        StringBuilder sb = new StringBuilder("{\"class\":[");
        for (int i = 0; i < CATES.length; i++) {
            if (i > 0) sb.append(',');
            sb.append("{\"type_id\":\"").append(esc(CATES[i][1]))
                    .append("\",\"type_name\":\"").append(esc(CATES[i][0])).append("\"}");
        }
        return sb.append("]}").toString();
    }

    @Override
    public String categoryContent(String tid, String pg, boolean filter, HashMap<String, String> ext) {
        String url = "https://live.qq.com/api/live/vlist?page_size=60&shortName="
                + enc(tid) + "&page=" + pg;
        String body = get(url, REFERER);
        StringBuilder list = new StringBuilder();
        int n = 0;
        try {
            Object root = MiniJson.parse(body);
            Object data = MiniJson.get(root, "data");
            Object arr = MiniJson.get(data, "result");
            if (arr instanceof List) {
                for (Object o : (List<?>) arr) {
                    String id = MiniJson.str(MiniJson.get(o, "room_id"));
                    String name = MiniJson.str(MiniJson.get(o, "room_name")).trim();
                    String pic = MiniJson.str(MiniJson.get(o, "room_src"));
                    String remark = MiniJson.str(MiniJson.get(o, "game_name")).trim();
                    if (id.isEmpty()) continue;
                    if (n > 0) list.append(',');
                    list.append("{\"vod_id\":\"").append(esc(id))
                            .append("\",\"vod_name\":\"").append(esc(name))
                            .append("\",\"vod_pic\":\"").append(esc(pic))
                            .append("\",\"vod_remarks\":\"").append(esc(remark)).append("\"}");
                    n++;
                }
            }
        } catch (Exception ignored) {
        }
        return "{\"page\":" + pg + ",\"pagecount\":999,\"limit\":60,\"total\":999,"
                + "\"list\":[" + list + "]}";
    }

    @Override
    public String detailContent(List<String> ids) {
        String id = ids.get(0);
        String html = get("https://m.live.qq.com/" + id, REFERER);
        String status = pick(html, "\"show_status\"\\s*:\\s*\"?(\\d)");
        String name = pick(html, "\"room_name\"\\s*:\\s*\"([^\"]{1,120})\"");
        String pic = pick(html, "\"room_src\"\\s*:\\s*\"([^\"]{1,300})\"");
        String game = pick(html, "\"game_name\"\\s*:\\s*\"([^\"]{1,60})\"");
        String nick = pick(html, "\"nickname\"\\s*:\\s*\"([^\"]{1,60})\"");
        String hls = pick(html, "\"hls_url\"\\s*:\\s*\"([^\"]{1,600})\"");
        if (hls.isEmpty()) {
            // 直播间没开播/已结束：正文仍然返回，交给播放器提示
            return "{\"list\":[{\"vod_id\":\"" + esc(id) + "\",\"vod_name\":\""
                    + esc(name) + "\",\"vod_pic\":\"" + esc(pic) + "\",\"vod_content\":\"当前未开播\"}]}";
        }
        // 注意：hls_url 的签名（timestamp/secret/token）只有约 10 秒有效期，
        // 所以这里只放房间号，播放时再去现场换新链接，否则播放器拿到时已 403。
        String play = esc(game + "$" + id);
        return "{\"list\":[{\"vod_id\":\"" + esc(id) + "\",\"vod_name\":\"" + esc(name)
                + "\",\"vod_pic\":\"" + esc(pic) + "\",\"type_name\":\"" + esc(game)
                + "\",\"vod_remarks\":\"" + esc(nick) + "\",\"vod_content\":\"\""
                + ",\"vod_play_from\":\"企鹅体育\",\"vod_play_url\":\"" + play + "\"}]}";
    }

    @Override
    public String searchContent(String key, boolean quick) {
        return "{\"list\":[]}";
    }

    @Override
    public String playerContent(String flag, String id, List<String> vipFlags) {
        // id 是房间号：现场换一次新签名链接（有效期约 10 秒，必须即取即播）
        String roomId = id == null ? "" : id.trim();
        if (roomId.contains("$")) roomId = roomId.substring(roomId.lastIndexOf('$') + 1);
        String html = get("https://m.live.qq.com/" + roomId, REFERER);
        String hls = pick(html, "\"hls_url\"\\s*:\\s*\"([^\"]{1,600})\"");
        if (!hls.isEmpty()) {
            hls = hls.replace("\\/", "/");
            return "{\"parse\":0,\"jx\":0,\"url\":\"" + esc(hls) + "\",\"header\":{\"Referer\":\""
                    + REFERER + "\",\"User-Agent\":\"" + UA + "\"}}";
        }
        // 抓不到（未开播/已结束）→ 让播放器去嗅探直播间页面
        return "{\"parse\":1,\"jx\":1,\"url\":\"https://m.live.qq.com/" + esc(roomId)
                + "\",\"header\":{\"Referer\":\"" + REFERER + "\",\"User-Agent\":\"" + UA + "\"}}";
    }

    // ---------------- 工具 ----------------

    private static String pick(String src, String regex) {
        try {
            Matcher m = Pattern.compile(regex).matcher(src);
            if (m.find()) return m.group(1);
        } catch (Exception ignored) {
        }
        return "";
    }

    private static String enc(String s) {
        try {
            return java.net.URLEncoder.encode(s == null ? "" : s, "UTF-8");
        } catch (Exception e) {
            return "";
        }
    }

    private static String esc(String s) {
        if (s == null) return "";
        StringBuilder sb = new StringBuilder(s.length() + 8);
        for (char c : s.toCharArray()) {
            switch (c) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append(" "); break;
                case '\r': sb.append(" "); break;
                case '\t': sb.append(" "); break;
                default:
                    if (c < 0x20) sb.append(' ');
                    else sb.append(c);
            }
        }
        return sb.toString();
    }

    private static String get(String url, String referer) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(15000);
            c.setReadTimeout(15000);
            c.setInstanceFollowRedirects(true);
            c.setRequestProperty("User-Agent", UA);
            c.setRequestProperty("Referer", referer);
            c.setRequestProperty("Accept", "*/*");
            InputStream in = c.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int len;
            while ((len = in.read(buf)) > 0) bo.write(buf, 0, len);
            in.close();
            return new String(bo.toByteArray(), "UTF-8");
        } catch (Exception e) {
            return "";
        } finally {
            if (c != null) c.disconnect();
        }
    }

    /** 极简 JSON：够读这个接口就行 */
    static class MiniJson {
        private final String s;
        private int i;

        private MiniJson(String s) {
            this.s = s;
            this.i = 0;
        }

        static Object parse(String text) {
            MiniJson p = new MiniJson(text == null ? "" : text);
            p.ws();
            Object v = p.value();
            return v;
        }

        static Object get(Object o, String key) {
            if (o instanceof Map) return ((Map<?, ?>) o).get(key);
            return null;
        }

        static String str(Object o) {
            if (o == null) return "";
            if (o instanceof Double) {
                double d = (Double) o;
                if (d == Math.floor(d)) return String.valueOf((long) d);
            }
            return String.valueOf(o);
        }

        private void ws() {
            while (i < s.length() && Character.isWhitespace(s.charAt(i))) i++;
        }

        private Object value() {
            if (i >= s.length()) return null;
            char c = s.charAt(i);
            if (c == '{') return obj();
            if (c == '[') return arr();
            if (c == '"') return str();
            if (s.startsWith("true", i)) { i += 4; return Boolean.TRUE; }
            if (s.startsWith("false", i)) { i += 5; return Boolean.FALSE; }
            if (s.startsWith("null", i)) { i += 4; return null; }
            return num();
        }

        private Map<String, Object> obj() {
            Map<String, Object> m = new LinkedHashMap<String, Object>();
            i++;
            ws();
            if (i < s.length() && s.charAt(i) == '}') { i++; return m; }
            while (i < s.length()) {
                ws();
                if (i >= s.length() || s.charAt(i) != '"') break;
                String k = str();
                ws();
                if (i < s.length() && s.charAt(i) == ':') i++;
                ws();
                m.put(k, value());
                ws();
                if (i < s.length() && s.charAt(i) == ',') { i++; continue; }
                if (i < s.length() && s.charAt(i) == '}') i++;
                break;
            }
            return m;
        }

        private List<Object> arr() {
            List<Object> l = new ArrayList<Object>();
            i++;
            ws();
            if (i < s.length() && s.charAt(i) == ']') { i++; return l; }
            while (i < s.length()) {
                ws();
                l.add(value());
                ws();
                if (i < s.length() && s.charAt(i) == ',') { i++; continue; }
                if (i < s.length() && s.charAt(i) == ']') i++;
                break;
            }
            return l;
        }

        private String str() {
            StringBuilder sb = new StringBuilder();
            i++;
            while (i < s.length()) {
                char c = s.charAt(i++);
                if (c == '"') break;
                if (c == '\\' && i < s.length()) {
                    char e = s.charAt(i++);
                    switch (e) {
                        case 'n': sb.append('\n'); break;
                        case 't': sb.append('\t'); break;
                        case 'r': sb.append('\r'); break;
                        case 'b': sb.append('\b'); break;
                        case 'f': sb.append('\f'); break;
                        case 'u':
                            if (i + 4 <= s.length()) {
                                sb.append((char) Integer.parseInt(s.substring(i, i + 4), 16));
                                i += 4;
                            }
                            break;
                        default: sb.append(e);
                    }
                } else {
                    sb.append(c);
                }
            }
            return sb.toString();
        }

        private Object num() {
            int st = i;
            while (i < s.length() && "-+.eE0123456789".indexOf(s.charAt(i)) >= 0) i++;
            try {
                return Double.valueOf(s.substring(st, i));
            } catch (Exception e) {
                return null;
            }
        }
    }
}
