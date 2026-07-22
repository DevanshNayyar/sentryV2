using System.Security.Cryptography;
class App {
    public byte[] Handle(byte[] data) {
        var sha = SHA256.Create();       // SHA-256 strong -> SILENT
        return sha.ComputeHash(data);
    }
}
