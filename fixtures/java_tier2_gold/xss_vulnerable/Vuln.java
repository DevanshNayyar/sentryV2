import java.util.Map;
import java.io.PrintWriter;
public class Vuln {
    public void handle(Map<String,String> p, PrintWriter out) {
        String q = p.get("q");
        out.write(q);
    }
}
