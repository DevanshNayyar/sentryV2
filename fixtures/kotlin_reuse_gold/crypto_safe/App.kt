import java.security.MessageDigest
fun handle(data: ByteArray): ByteArray {
    val md = MessageDigest.getInstance("SHA-256")  // strong -> SILENT
    return md.digest(data)
}
