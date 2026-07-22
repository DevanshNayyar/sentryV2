using System.Diagnostics;
public class Handler {
  public void HandleRequest(string cmd) {
    Debug.WriteLine(cmd); // SAFE: System.Diagnostics.Debug.WriteLine
  }
}
