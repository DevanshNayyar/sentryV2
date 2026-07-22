import java.util.Map;
public class Vuln {
    public void handle(Map<String,String> p) throws Exception {
        String cmd = p.get("cmd");
        Runtime.getRuntime().exec(cmd);
    }
}
