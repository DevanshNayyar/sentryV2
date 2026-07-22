import java.io.IOException
class Handler {
  @Throws(IOException::class)
  fun handleRequest(cmd: String) {
    Runtime.getRuntime().exec(cmd) // SINK: java.lang.Runtime.exec
  }
}
