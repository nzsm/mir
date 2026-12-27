import com.github.catvod.spider.Mqtv;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class Test {
    public static void main(String[] args) throws Exception {
        String host = args.length > 0 ? args[0] : "";
        Mqtv s = new Mqtv();
        s.init(null, host);

        String home = s.homeContent(true);
        System.out.println("HOME  " + home);

        String cat = s.categoryContent("/type/ct", "1", true, new HashMap<String, String>());
        Matcher m = Pattern.compile("\"vod_id\":\"([^\"]+)\",\"vod_name\":\"([^\"]+)\"").matcher(cat);
        List<String> ids = new ArrayList<String>();
        int n = 0;
        while (m.find() && n++ < 25) ids.add(m.group(1));
        System.out.println("CAT   " + cat.length() + " 字节, 列表条数 " + ids.size()
                + (ids.isEmpty() ? "" : " 首条 " + ids.get(0)));

        String search = s.searchContent("仙逆", true);
        Matcher ms = Pattern.compile("\"vod_id\":\"([^\"]+)\",\"vod_name\":\"([^\"]+)\"").matcher(search);
        String firstSearchId = null;
        int cnt = 0;
        while (ms.find()) {
            if (cnt++ == 0) firstSearchId = ms.group(1);
        }
        System.out.println("SEARCH " + search.length() + " 字节, 命中 " + cnt + " 条");

        String target = ids.isEmpty() ? firstSearchId : ids.get(0);
        if (target == null) {
            System.out.println("DETAIL 无可用 id，跳过");
            return;
        }
        List<String> one = new ArrayList<String>();
        one.add(target);
        String detail = s.detailContent(one);
        System.out.println("DETAIL " + detail.length() + " 字节");

        Matcher mf = Pattern.compile("\"vod_play_from\":\"([^\"]*)\"").matcher(detail);
        if (mf.find()) System.out.println("  线路: " + mf.group(1));
        Matcher mu = Pattern.compile("\"vod_play_url\":\"([^\"]*)\"").matcher(detail);
        if (mu.find()) {
            String pu = mu.group(1);
            System.out.println("  剧集串长度 " + pu.length());
            String[] lines = pu.split("\\$\\$\\$");
            String[] eps = lines[0].split("#");
            System.out.println("  线路1 集数 " + eps.length + " 首集 " + eps[0].substring(0, Math.min(60, eps[0].length())));
            // TVBox 传给 playerContent 的是「集名$」之后的那段
            int dollar = eps[0].indexOf('$');
            String vid = dollar >= 0 ? eps[0].substring(dollar + 1) : eps[0];
            System.out.println("  vid  " + vid);
            String play = s.playerContent("线路1", vid, new ArrayList<String>());
            System.out.println("PLAY  " + play.substring(0, Math.min(240, play.length())));
        }
    }
}
