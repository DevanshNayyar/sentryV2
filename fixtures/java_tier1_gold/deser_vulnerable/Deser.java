// Java Tier-1 e2e: insecure deserialization (vulnerable). A sibling enables polymorphic default
// typing with no PolymorphicTypeValidator -> dangerous.
import com.fasterxml.jackson.databind.ObjectMapper;

public class Deser {
    public Object fromJson(String body) throws Exception {
        ObjectMapper mapper = new ObjectMapper();
        mapper.enableDefaultTyping();                    // enables polymorphic typing, no validator
        return mapper.readValue(body, Object.class);     // SINK
    }
}
