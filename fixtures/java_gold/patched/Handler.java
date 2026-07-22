// Gold patched Java sample for lang.java adapter-polarity gate.
// The handler reaches only java.lang.Runtime.gc (benign, same class, not exec).
import java.io.IOException;

public class Handler {
    public void handleRequest(String cmd) throws IOException {
        Runtime.getRuntime().gc(); // SAFE: java.lang.Runtime.gc, not exec
    }
}
