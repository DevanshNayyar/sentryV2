import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.jdbc.core.JdbcTemplate;

@RestController
public class CarController {
    private JdbcTemplate jdbc;

    @GetMapping("/vuln")
    public String vuln(@RequestParam String id) {
        return jdbc.queryForObject("SELECT name FROM cars WHERE id='" + id + "'", String.class);
    }
}
