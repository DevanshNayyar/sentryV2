import java.util.Map;
import javax.naming.directory.DirContext;
import javax.naming.directory.SearchControls;
public class Vuln {
    public void handle(Map<String,String> p, DirContext ctx) throws Exception {
        String u = p.get("user");
        ctx.search("ou=people", "(uid=" + u + ")", new SearchControls());
    }
}
