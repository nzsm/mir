import com.github.catvod.spider.Qie;
import java.util.*;

public class Test {
    public static void main(String[] a) throws Exception {
        Qie s = new Qie();
        System.out.println("分类: " + s.homeContent(false));
        String list = s.categoryContent("Basketball", "1", false, new HashMap<String, String>());
        System.out.println("列表长度 " + list.length() + " -> " + list.substring(0, Math.min(240, list.length())));
        // 从列表里抠第一个 vod_id
        String id = "";
        int p = list.indexOf("\"vod_id\":\"");
        if (p > 0) { int e = list.indexOf('"', p + 10); id = list.substring(p + 10, e); }
        System.out.println("取到 id = " + id);
        String d = s.detailContent(new ArrayList<String>(Arrays.asList(id)));
        System.out.println("详情 " + d.length() + " -> " + d.substring(0, Math.min(300, d.length())));
        String u = "";
        p = d.indexOf("\"vod_play_url\":\"");
        if (p > 0) {
            String seg = d.substring(p + 16);
            int e = seg.indexOf('$'); int e2 = seg.indexOf('#');
            if (e > 0) u = seg.substring(e + 1, e2 > 0 ? e2 : seg.length());
        }
        System.out.println("直链 = " + (u.length() > 100 ? u.substring(0, 100) : u));
        System.out.println("播放 = " + s.playerContent("企鹅体育", u, new ArrayList<String>()));
    }
}
