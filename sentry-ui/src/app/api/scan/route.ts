/**
 * Server-side proxy to the FastAPI `service/` (plan #5, step 1). It exists so the
 * API key stays server-side (never shipped to the browser) and CORS is a non-issue:
 * the browser talks only to same-origin `/api/scan`; this handler talks to the service.
 *
 * Outside the Wall — pure transport. It forwards the request, normalizes the service's
 * thin `ScanResult` (never invents a field), caches it by `scan_id` so `/scans/[id]`
 * can render it, and passes service errors through honestly.
 *
 *   SERVICE_URL          where the scan service lives (default uvicorn 127.0.0.1:8000)
 *   SENTRY_SVC_API_KEY   optional X-API-Key; sent iff set (localhost service = no key)
 */
import { putLiveScan, toLiveScanResult } from "@/lib/liveScan";

export const dynamic = "force-dynamic";
// A real scan drives Joern (minutes). Give the handler room where the platform honors it.
export const maxDuration = 800;

const SERVICE_URL = process.env.SERVICE_URL ?? "http://127.0.0.1:8000";

function svcHeaders(extra?: Record<string, string>): Record<string, string> {
  const headers: Record<string, string> = { ...extra };
  const key = process.env.SENTRY_SVC_API_KEY;
  if (key) headers["X-API-Key"] = key;
  return headers;
}

export async function POST(request: Request): Promise<Response> {
  const contentType = request.headers.get("content-type") ?? "";

  let upstream: Response;
  try {
    if (contentType.includes("application/json")) {
      const body = await request.json();
      upstream = await fetch(`${SERVICE_URL}/scan`, {
        method: "POST",
        headers: svcHeaders({ "content-type": "application/json" }),
        body: JSON.stringify(body),
      });
    } else if (contentType.includes("multipart/form-data")) {
      // Forward the upload as-is (the service accepts a `file` and/or `github_url` field).
      const form = await request.formData();
      upstream = await fetch(`${SERVICE_URL}/scan`, {
        method: "POST",
        headers: svcHeaders(),
        body: form,
      });
    } else {
      return Response.json(
        { detail: "send application/json {github_url} or multipart/form-data" },
        { status: 415 },
      );
    }
  } catch (err) {
    // The service is unreachable (parked/not started) — an honest 502, not a fake result.
    return Response.json(
      { detail: `scan service unreachable at ${SERVICE_URL}: ${String(err)}` },
      { status: 502 },
    );
  }

  const text = await upstream.text();

  if (!upstream.ok) {
    // Pass the service's own error through — its `detail` is already the honest reason
    // (413 too large, 400 bad input, 504 timeout, 401 auth, …). Never mask it as success.
    let detail: string = text;
    try {
      const parsed = JSON.parse(text);
      if (parsed && typeof parsed.detail === "string") detail = parsed.detail;
    } catch {
      /* non-JSON error body — forward the raw text */
    }
    return Response.json({ detail }, { status: upstream.status });
  }

  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    return Response.json(
      { detail: "scan service returned a non-JSON body" },
      { status: 502 },
    );
  }

  let result;
  try {
    result = toLiveScanResult(raw);
  } catch (err) {
    return Response.json({ detail: String(err) }, { status: 502 });
  }

  putLiveScan(result);
  // Return only what the client needs to route to the live view — the full result is
  // read server-side from the store by `/scans/[id]` (the machine data never round-trips
  // through the browser as something the client could tamper with).
  return Response.json({
    scan_id: result.scan_id,
    node_count: result.nodes,
    edge_count: result.edges,
    finding_count: result.findings.length,
  });
}
