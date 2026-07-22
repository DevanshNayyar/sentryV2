import java.security.MessageDigest
fun handle(data: ByteArray): ByteArray {
    val md = MessageDigest.getInstance("MD5")   // weak -> FIRES (reuses Java entry)
    return md.digest(data)
}
