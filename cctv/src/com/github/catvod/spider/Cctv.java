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
 * 央视片库（原 py 脚本 cctv.py 的 Java 重写版，明文，可改）
 * 列表：api.cntv.cn/list/getVideoAlbumList?channelid={分类}&p={页}&n=24
 * 剧集：api.cntv.cn/NewVideo/getVideoListByAlbumIdNew?id={id}&serviceId=tvcctv
 * 播放：videoinfoByGuid → vdn.apps.cntv.cn/api/getHttpVideoInfo.do → hls_url
 */
public class Cctv extends Spider {

    private static final String UA = "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 "
            + "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36";
    private static final String[][] CATES = {
            {"电视剧", "CHAL1460955853485115"},
            {"纪录片", "CHAL1460955924871139"},
            {"动画片", "CHAL1460955899450127"},
            {"特别节目", "CHAL1460955953877151"}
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
        String url = "https://api.cntv.cn/list/getVideoAlbumList?channelid=" + enc(tid)
                + "&area=&sc=&fc=&year=&letter=&p=" + pg
                + "&n=24&serviceId=tvcctv&topv=1&t=json";
        String body = get(url, "https://tv.cctv.com/");
        StringBuilder list = new StringBuilder();
        int n = 0;
        try {
            Object arr = MiniJson.get(MiniJson.get(MiniJson.parse(body), "data"), "list");
            if (arr instanceof List) {
                for (Object o : (List<?>) arr) {
                    String id = MiniJson.str(MiniJson.get(o, "id"));
                    String name = MiniJson.str(MiniJson.get(o, "title"));
                    String pic = MiniJson.str(MiniJson.get(o, "image"));
                    String year = MiniJson.str(MiniJson.get(o, "year"));
                    String cnt = MiniJson.str(MiniJson.get(o, "count"));
                    String area = MiniJson.str(MiniJson.get(o, "area"));
                    if (id.isEmpty()) continue;
                    String remark = (year.isEmpty() ? "" : year + " ") + (area.isEmpty() ? "" : area + " ")
                            + (cnt.isEmpty() ? "" : cnt + "集");
                    if (n > 0) list.append(',');
                    list.append("{\"vod_id\":\"").append(esc(id))
                            .append("\",\"vod_name\":\"").append(esc(name))
                            .append("\",\"vod_pic\":\"").append(esc(pic))
                            .append("\",\"vod_remarks\":\"").append(esc(remark.trim())).append("\"}");
                    n++;
                }
            }
        } catch (Exception ignored) {
        }
        return "{\"page\":" + pg + ",\"pagecount\":999,\"limit\":24,\"total\":999,"
                + "\"list\":[" + list + "]}";
    }

    @Override
    public String detailContent(List<String> ids) {
        String id = ids.get(0);
        String body = get("https://api.cntv.cn/NewVideo/getVideoListByAlbumIdNew?id=" + enc(id)
                + "&serviceId=tvcctv&p=1&n=100&mode=0&pub=1", "https://tv.cctv.com/");
        List<String[]> eps = new ArrayList<String[]>();
        try {
            Object arr = MiniJson.get(MiniJson.get(MiniJson.parse(body), "data"), "list");
            if (arr instanceof List) {
                for (Object o : (List<?>) arr) {
                    String title = MiniJson.str(MiniJson.get(o, "title"));
                    String guid = MiniJson.str(MiniJson.get(o, "guid"));
                    if (guid.isEmpty()) continue;
                    eps.add(new String[]{title, guid});
                }
            }
        } catch (Exception ignored) {
        }
        if (eps.isEmpty()) {
            return "{\"list\":[{\"vod_id\":\"" + esc(id) + "\",\"vod_name\":\"央视片库\","
                    + "\"vod_content\":\"该专辑没有可播剧集\"}]}";
        }
        // 用第一集标题推断专辑名：《xxx》 第1集 → 《xxx》
        String album = eps.get(0)[0].replaceAll("\\s*第\\s*\\d+\\s*[集话期].*$", "").trim();
        StringBuilder play = new StringBuilder();
        for (int i = 0; i < eps.size(); i++) {
            if (i > 0) play.append('#');
            String t = eps.get(i)[0].replaceAll("^.*?第\\s*(\\d+)\\s*[集话期].*$", "第$1集");
            if (t.length() > 16 || t.contains("$")) t = "第" + (i + 1) + "集";
            play.append(esc(t)).append('$').append(esc(eps.get(i)[1]));
        }
        return "{\"list\":[{\"vod_id\":\"" + esc(id) + "\",\"vod_name\":\"" + esc(album)
                + "\",\"vod_pic\":\"\",\"type_name\":\"央视片库\",\"vod_remarks\":\"共" + eps.size() + "集\""
                + ",\"vod_content\":\"\""
                + ",\"vod_play_from\":\"央视\",\"vod_play_url\":\"" + play + "\"}]}";
    }

    @Override
    public String searchContent(String key, boolean quick) {
        return "{\"list\":[]}";
    }

    @Override
    public String playerContent(String flag, String id, List<String> vipFlags) {
        // id 是剧集的 guid，先换 vid，再换 m3u8
        String info = get("https://api.cntv.cn/video/videoinfoByGuid?guid=" + enc(id)
                + "&serviceId=tvcctv", "https://tv.cctv.com/");
        String vid = pick(info, "\"vid\"\\s*:\\s*\"([^\"]+)\"");
        if (vid.isEmpty()) {
            return "{\"parse\":1,\"jx\":0,\"url\":\"" + esc(id) + "\",\"header\":{}}";
        }
        String vdn = get("https://vdn.apps.cntv.cn/api/getHttpVideoInfo.do?pid=" + enc(vid)
                + "&client=flash&im=0&tsp=1&vn=2015&vc=&uid=&yspp=1&ysv=&vp=1&yslogin=&yspplogin=&t=",
                "https://tv.cctv.com/");
        String hls = pick(vdn, "\"hls_url\"\\s*:\\s*\"([^\"]+)\"");
        if (hls.isEmpty()) {
            // 备用：manifest 里的其它地址
            hls = pick(vdn, "\"hls_h5e_url\"\\s*:\\s*\"([^\"]+)\"");
        }
        if (hls.isEmpty()) {
            return "{\"parse\":1,\"jx\":0,\"url\":\"" + esc(id) + "\",\"header\":{}}";
        }
        hls = hls.replace("\\/", "/");
        return "{\"parse\":0,\"jx\":0,\"url\":\"" + esc(hls)
                + "\",\"header\":{\"User-Agent\":\"" + UA + "\"}}";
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
                case '\n': case '\r': case '\t': sb.append(' '); break;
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

    /** 极简 JSON */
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
            return p.value();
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
