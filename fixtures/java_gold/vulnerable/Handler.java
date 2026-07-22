// Gold vulnerable Java sample for lang.java adapter-polarity gate.
// The request handler reaches java.lang.Runtime.exec with attacker input (the sink).
import java.io.IOException;

public class Handler {
    public void handleRequest(String cmd) throws IOException {
        Runtime.getRuntime().exec(cmd); // SINK: java.lang.Runtime.exec
    }
}
