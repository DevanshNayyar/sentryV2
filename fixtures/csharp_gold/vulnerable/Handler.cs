using System.Diagnostics;
public class Handler {
  public void HandleRequest(string cmd) {
    Process.Start(cmd); // SINK: System.Diagnostics.Process.Start
  }
}
