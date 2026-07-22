// Gold patched Go sample for lang.go adapter-polarity gate.
// The exposed HTTP handler reaches only os/exec.LookPath (benign, same module,
// short name "LookPath" != "Command") — the vulnerable sink is never resolved.
package main

import (
	"net/http"
	"os/exec"
)

func handleRequest(w http.ResponseWriter, r *http.Request) {
	name := r.URL.Query().Get("cmd")
	path, _ := exec.LookPath(name) // SAFE: os/exec.LookPath, not Command
	w.Write([]byte(path))
}

func main() {
	http.HandleFunc("/run", handleRequest)
	http.ListenAndServe(":8080", nil)
}
