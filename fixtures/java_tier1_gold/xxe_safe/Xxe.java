// Java Tier-1 e2e: XXE (safe). A sibling setFeature disallows doctypes -> must stay SILENT.
import javax.xml.parsers.SAXParserFactory;
import javax.xml.parsers.SAXParser;
import java.io.InputStream;

public class Xxe {
    public void parse(InputStream in) throws Exception {
        SAXParserFactory spf = SAXParserFactory.newInstance();
        spf.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true); // hardened
        SAXParser p = spf.newSAXParser();
        p.parse(in, null); // SINK, but the sibling hardening makes it safe
    }
}
