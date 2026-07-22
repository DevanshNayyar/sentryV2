// Gold vulnerable Go sample for lang.go adapter-polarity gate.
// The exposed HTTP handler reaches os/exec.Command with attacker-controlled input
// (the sink). Discriminating hop vs patched: exec.Command (short name "Command").
package main

import (
	"net/http"
	"os/exec"
)

func handleRequest(w http.ResponseWriter, r *http.Request) {
	cmd := r.URL.Query().Get("cmd")
	out, _ := exec.Command("sh", "-c", cmd).Output() // SINK: os/exec.Command
	w.Write(out)
}

func main() {
	http.HandleFunc("/run", handleRequest)
	http.ListenAndServe(":8080", nil)
}
