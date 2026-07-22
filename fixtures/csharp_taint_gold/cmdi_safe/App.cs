using System.Diagnostics;
class App {
    public void Handle() {
        string input = "/bin/true";
        Process.Start(input);   // constant command -> safe
    }
}
