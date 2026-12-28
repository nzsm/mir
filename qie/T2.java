import com.github.catvod.spider.Qie;
import java.util.*;
public class T2 {
  public static void main(String[] a) throws Exception {
    Qie s = new Qie();
    String d = s.detailContent(Arrays.asList("10200809"));
    System.out.println("详情: " + d.substring(0, Math.min(420, d.length())));
    long t0 = System.currentTimeMillis();
    String p = s.playerContent("企鹅体育", "10200809", new ArrayList<String>());
    System.out.println("播放(" + (System.currentTimeMillis()-t0) + "ms): " + p);
  }
}
