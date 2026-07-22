// Java Tier-1 e2e: insecure deserialization (safe). Plain readValue, no default typing -> SILENT.
import com.fasterxml.jackson.databind.ObjectMapper;

public class Deser {
    public Object fromJson(String body) throws Exception {
        ObjectMapper mapper = new ObjectMapper();
        return mapper.readValue(body, Object.class);     // SINK, but no default-typing sibling
    }
}
