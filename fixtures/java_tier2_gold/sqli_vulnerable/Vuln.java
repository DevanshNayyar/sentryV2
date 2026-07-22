import org.springframework.jdbc.core.JdbcTemplate;
import java.util.Map;

public class Vuln {
    JdbcTemplate jdbc;
    public void handle(Map<String,String> queryParams) {
        String id = queryParams.get("id");
        String sql = "SELECT * FROM users WHERE id = '" + id + "'";
        jdbc.query(sql, new Object[]{});
    }
}
