// Java Tier-1 e2e: weak crypto (safe). Same symbols, approved arguments -> must stay SILENT.
import javax.crypto.Cipher;
import java.security.MessageDigest;

public class Crypto {
    public void run() throws Exception {
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding"); // safe: authenticated mode
        MessageDigest md = MessageDigest.getInstance("SHA-256"); // safe
    }
}
