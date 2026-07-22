import java.util.Map;
import java.nio.file.Paths;
import java.nio.file.Path;
public class Safe {
    public Path handle(Map<String,String> p) {
        String f = p.get("file");
        return Paths.get("/srv/data/fixed.txt");
    }
}
