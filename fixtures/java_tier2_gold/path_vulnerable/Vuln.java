import java.util.Map;
import java.nio.file.Paths;
import java.nio.file.Path;
public class Vuln {
    public Path handle(Map<String,String> p) {
        String f = p.get("file");
        return Paths.get(f);
    }
}
