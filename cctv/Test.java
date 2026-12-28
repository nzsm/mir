import com.github.catvod.spider.Cctv;
import java.util.*;

public class Test {
    public static void main(String[] a) throws Exception {
        Cctv s = new Cctv();
        System.out.println("--- homeContent ---");
        System.out.println(s.homeContent(false));
        System.out.println("--- categoryContent 电视剧 p1 ---");
        String c = s.categoryContent("CHAL1460955853485115", "1", false, new HashMap<String,String>());
        System.out.println(c.substring(0, Math.min(600, c.length())));
        System.out.println("--- detailContent ---");
        String d = s.detailContent(Arrays.asList("VIDA2N6qHwUTZVsQjVCXA6BR261214"));
        System.out.println(d.substring(0, Math.min(700, d.length())));
        System.out.println("--- playerContent ---");
        System.out.println(s.playerContent("央视", "7a77fb36b1d74d9682b33475441a1d5e", new ArrayList<String>()));
    }
}
