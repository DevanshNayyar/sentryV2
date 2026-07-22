/**
 * A faithful, dependency-free double of the FastAPI `service/` POST /scan, for the
 * Playwright integration gate. It returns the EXACT thin shape the real service emits
 * (service/scan_service.py::_serialize) — so the gate proves the UI↔service transport
 * and the honest render, without needing Joern/JVM/network (which make a real scan too
 * slow and non-deterministic to gate on). The real end-to-end is proven separately by
 * the manual browser-verify drive against the real service.
 *
 * Polarity is driven by the requested URL: a "clean/empty" repo yields zero findings
 * (negative), anything else yields real findings (positive).
 */
import { createServer } from "node:http";

const PORT = Number(process.env.STUB_PORT ?? 8811);

function payload(githubUrl) {
  const empty = /empty|clean|safe/i.test(githubUrl || "");
  if (empty) {
    return {
      source: { kind: "github_url", url: githubUrl },
      scan_id: "live0000cleanbeefcleanbeefcleanbeefcleanbeef",
      commit_sha: "0000000000000000000000000000000000000000",
      nodes: 812,
      edges: 1044,
      findings: [],
    };
  }
  return {
    source: { kind: "github_url", url: githubUrl },
    scan_id: "live0000feedfacefeedfacefeedfacefeedfacefeed",
    commit_sha: "1111111111111111111111111111111111111111",
    nodes: 12213,
    edges: 18874,
    findings: [
      {
        finding_type: "reachable_tainted_sink",
        verdict_query_version: "reachable_tainted_sink@1",
        confidence: "provisional",
        provenance: "inferred",
        evidence: [
          ["this.jdbc.query", "getCarInformationLevel3:...(java.lang.String)"],
        ],
      },
      {
        finding_type: "secret_reachable",
        verdict_query_version: "secret_reachable@1",
        confidence: "strict",
        provenance: "proven",
        evidence: [["aws_access_key_id", "src/config/prod.properties:12"]],
      },
    ],
  };
}

const server = createServer((req, res) => {
  if (req.method === "GET" && req.url === "/health") {
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ status: "ok" }));
    return;
  }
  if (req.method === "POST" && req.url === "/scan") {
    let body = "";
    req.on("data", (c) => (body += c));
    req.on("end", () => {
      let githubUrl = "";
      try {
        githubUrl = JSON.parse(body || "{}").github_url || "";
      } catch {
        /* leave empty -> positive payload */
      }
      res.writeHead(200, { "content-type": "application/json" });
      res.end(JSON.stringify(payload(githubUrl)));
    });
    return;
  }
  res.writeHead(404, { "content-type": "application/json" });
  res.end(JSON.stringify({ detail: "not found" }));
});

server.listen(PORT, "127.0.0.1", () => {
  console.log(`stub scan-service listening on http://127.0.0.1:${PORT}`);
});
