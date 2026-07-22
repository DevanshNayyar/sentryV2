import java.util.Map;
import org.springframework.jdbc.core.JdbcTemplate;
public class Safe {
    JdbcTemplate jdbc;
    void run(String id) {
        jdbc.query("SELECT * FROM t WHERE id = ?", new Object[]{id});
    }
    public void handle(Map<String,String> p) {
        String id = p.get("id");
        run(id);
    }
}
