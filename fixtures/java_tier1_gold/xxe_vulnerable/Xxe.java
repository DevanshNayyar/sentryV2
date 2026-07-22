// Java Tier-1 e2e: XXE (vulnerable). Parses with NO setFeature hardening sibling -> dangerous.
import javax.xml.parsers.SAXParserFactory;
import javax.xml.parsers.SAXParser;
import java.io.InputStream;

public class Xxe {
    public void parse(InputStream in) throws Exception {
        SAXParserFactory spf = SAXParserFactory.newInstance();
        SAXParser p = spf.newSAXParser();
        p.parse(in, null); // SINK reachable, no external-entity hardening
    }
}
