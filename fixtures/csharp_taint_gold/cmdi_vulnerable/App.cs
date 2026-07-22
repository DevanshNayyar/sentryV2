using System.Diagnostics;
class App {
    public void Handle() {
        string input = System.Console.ReadLine();
        Process.Start(input);   // cmd-injection: tainted process command
    }
}
