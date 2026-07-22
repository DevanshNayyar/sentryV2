import java.io.IOException
class Handler {
  @Throws(IOException::class)
  fun handleRequest(cmd: String) {
    Runtime.getRuntime().gc() // SAFE: java.lang.Runtime.gc
  }
}
