using System.Security.Cryptography;
class App {
    public byte[] Handle(byte[] data) {
        var md5 = MD5.Create();          // SINK: MD5 weak hash -> FIRES
        return md5.ComputeHash(data);
    }
}
