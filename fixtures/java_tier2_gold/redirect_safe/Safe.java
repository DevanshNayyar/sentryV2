import java.util.Map;
import javax.servlet.http.HttpServletResponse;
public class Safe {
    public void handle(Map<String,String> p, HttpServletResponse resp) throws Exception {
        String url = p.get("next");
        resp.sendRedirect("/home");
    }
}
