import java.util.Map;
import org.springframework.jdbc.core.JdbcTemplate;
public class Vuln {
    JdbcTemplate jdbc;
    void run(String q) {
        jdbc.query(q, new Object[]{});
    }
    public void handle(Map<String,String> p) {
        String id = p.get("id");
        run("SELECT * FROM t WHERE id='" + id + "'");
    }
}
