// Java Tier-1 e2e: weak crypto (vulnerable). SINKS: Cipher.getInstance(ECB), MessageDigest(MD5).
import javax.crypto.Cipher;
import java.security.MessageDigest;

public class Crypto {
    public void run() throws Exception {
        Cipher c = Cipher.getInstance("AES/ECB/PKCS5Padding"); // weak: ECB mode
        MessageDigest md = MessageDigest.getInstance("MD5");    // weak: MD5
    }
}
