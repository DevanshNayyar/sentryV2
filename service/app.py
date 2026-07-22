"""The FastAPI transport — thin by design. Routing, upload capping, concurrency, auth seam,
and error->HTTP mapping ONLY; every scan decision lives in ``scan_service`` / ``driver``.

Endpoints:
  GET  /health   -> liveness
  GET  /         -> a minimal drag-drop page (localhost convenience)
  POST /scan     -> a dropped .zip (multipart ``file``) OR a public ``github_url`` -> findings

Multi-user is wired here: ``require_principal`` resolves ``X-API-Key`` to a ``Principal`` (401 on
an unknown key; anonymous ``Principal('local')`` pass-through on localhost defaults), and the
``SlotManager`` enforces a global cap (503) plus a per-user cap (429). The principal threads into
``scan_service.run_scan`` for a per-user workspace + ``owner`` attribution.
"""
from __future__ import annotations

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from service import auth, scan_service
from service.auth import Principal
from service.config import Settings
from service.materialize import MaterializeError
from service.scan_service import ScanTimeout
from service.slots import Busy, QuotaExceeded, SlotManager

settings = Settings.from_env()
app = FastAPI(title="Sentry v2 scan service", version="0.1.0")

# Identity + fair concurrency, built once from the process settings. Both are module-level so a
# test can swap them; a redeploy re-reads settings/keystore at startup. The SlotManager enforces
# a global ceiling (excess -> 503) AND a per-user cap (excess -> 429) so one caller can't starve
# others — scans are heavy (Joern/JVM) and an honest reject beats a silent queue.
_auth_store = auth.build_store(settings)
_slots = SlotManager(settings.max_concurrency, settings.per_user_concurrency)


def require_principal(x_api_key: str | None = Header(default=None)) -> Principal:
    """Auth gate. The anonymous store (localhost default) resolves any caller to
    ``Principal('local')``; a configured keystore/single-key rejects an unknown or missing key
    with 401. This is the multi-user auth step, replacing the single-shared-key seam."""
    principal = _auth_store.resolve(x_api_key)
    if principal is None:
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Key")
    return principal


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


async def _read_capped(upload, cap: int) -> bytes:
    """Read an ``UploadFile`` into memory, aborting past ``cap`` (413). The multipart parser has
    already spooled the body to disk, so this bound is on what we pull back, not raw ingress."""
    buf = bytearray()
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > cap:
            raise HTTPException(status_code=413, detail=f"upload exceeds {cap} bytes")
    return bytes(buf)


@app.post("/scan")
async def scan(request: Request, principal: Principal = Depends(require_principal)) -> JSONResponse:
    """Run one scan for the authenticated ``principal``. Accepts multipart (``file`` and/or
    ``github_url``) or a JSON body ``{"github_url": "..."}``. Exactly one source must be
    supplied."""
    ctype = request.headers.get("content-type", "")
    zip_bytes: bytes | None = None
    github_url: str | None = None
    filename: str | None = None

    if ctype.startswith("application/json"):
        try:
            body = await request.json()
        except Exception as exc:  # noqa: BLE001 — malformed JSON is a client error
            raise HTTPException(status_code=400, detail=f"invalid json body: {exc}")
        github_url = (body or {}).get("github_url")
    elif ctype.startswith("multipart/form-data"):
        form = await request.form()
        url_field = form.get("github_url")
        github_url = str(url_field) if url_field else None
        upload = form.get("file")
        if upload is not None and hasattr(upload, "read"):
            filename = getattr(upload, "filename", None)
            zip_bytes = await _read_capped(upload, settings.max_upload_bytes)
    else:
        raise HTTPException(
            status_code=415,
            detail="send multipart/form-data (file and/or github_url) or application/json",
        )

    if (zip_bytes is None) == (github_url is None):
        raise HTTPException(
            status_code=400, detail="provide exactly one of a .zip upload or a github_url")

    try:
        _slots.acquire(principal.id)
    except QuotaExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc))
    except Busy as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    try:
        from starlette.concurrency import run_in_threadpool

        result = await run_in_threadpool(
            scan_service.run_scan,
            zip_bytes=zip_bytes,
            github_url=github_url,
            filename=filename,
            settings=settings,
            principal=principal,
        )
    except MaterializeError as exc:  # unsafe/unusable input -> client error
        raise HTTPException(status_code=400, detail=str(exc))
    except ScanTimeout as exc:
        raise HTTPException(status_code=504, detail=str(exc))
    except ValueError as exc:  # unresolvable target / bad arg combination
        raise HTTPException(status_code=422, detail=str(exc))
    finally:
        _slots.release(principal.id)

    return JSONResponse(result)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return _INDEX_HTML


_INDEX_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sentry v2 — scan a repo</title>
<style>
  :root { color-scheme: light dark; --bg:#0f1115; --card:#181b22; --fg:#e6e9ef; --mut:#9aa4b2;
          --acc:#5b9dff; --bad:#ff6b6b; --line:#2a2f3a; }
  * { box-sizing:border-box; }
  body { margin:0; font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
         background:var(--bg); color:var(--fg); }
  main { max-width:820px; margin:0 auto; padding:40px 20px; }
  h1 { font-size:22px; margin:0 0 4px; } p.sub { color:var(--mut); margin:0 0 28px; }
  #drop { border:2px dashed var(--line); border-radius:12px; padding:44px 20px; text-align:center;
          background:var(--card); transition:border-color .15s,background .15s; cursor:pointer; }
  #drop.hot { border-color:var(--acc); background:#1d2432; }
  #drop b { color:var(--acc); }
  .or { text-align:center; color:var(--mut); margin:16px 0; font-size:13px; letter-spacing:.08em; }
  .row { display:flex; gap:8px; }
  input[type=url] { flex:1; padding:11px 12px; border-radius:9px; border:1px solid var(--line);
                    background:var(--card); color:var(--fg); font-size:14px; }
  button { padding:11px 18px; border:0; border-radius:9px; background:var(--acc); color:#06122b;
           font-weight:600; cursor:pointer; } button:disabled { opacity:.5; cursor:default; }
  #status { margin:22px 0 8px; color:var(--mut); min-height:20px; }
  .finding { background:var(--card); border:1px solid var(--line); border-left:3px solid var(--bad);
             border-radius:9px; padding:12px 14px; margin:10px 0; }
  .finding h3 { margin:0 0 6px; font-size:15px; }
  .finding .meta { color:var(--mut); font-size:12.5px; margin-bottom:6px; }
  .finding ul { margin:6px 0 0; padding-left:18px; } .finding li { font-size:13px; color:var(--fg); }
  .ok { color:#48c78e; } pre.err { color:var(--bad); white-space:pre-wrap; }
  code { background:#0000002e; padding:1px 5px; border-radius:4px; }
</style></head><body><main>
  <h1>Sentry v2</h1><p class="sub">Drop a <code>.zip</code> or paste a public GitHub URL. Scans run in-process; large repos take minutes.</p>
  <div id="drop"><input id="file" type="file" accept=".zip" hidden>
    Drop a <b>.zip</b> here, or <b>click to choose</b><div id="fname" style="color:var(--mut);font-size:13px;margin-top:8px"></div></div>
  <div class="or">— OR —</div>
  <div class="row"><input id="url" type="url" placeholder="https://github.com/owner/repo">
    <button id="go">Scan</button></div>
  <div id="status"></div><div id="results"></div>
<script>
const drop=document.getElementById('drop'),file=document.getElementById('file'),fname=document.getElementById('fname'),
      url=document.getElementById('url'),go=document.getElementById('go'),status=document.getElementById('status'),results=document.getElementById('results');
let picked=null;
drop.onclick=()=>file.click();
file.onchange=()=>{picked=file.files[0]||null;fname.textContent=picked?picked.name:'';};
['dragover','dragenter'].forEach(e=>drop.addEventListener(e,ev=>{ev.preventDefault();drop.classList.add('hot');}));
['dragleave','drop'].forEach(e=>drop.addEventListener(e,ev=>{ev.preventDefault();drop.classList.remove('hot');}));
drop.addEventListener('drop',ev=>{const f=ev.dataTransfer.files[0];if(f){picked=f;file.files=ev.dataTransfer.files;fname.textContent=f.name;}});
go.onclick=async()=>{
  results.innerHTML='';const u=url.value.trim();
  if(!picked&&!u){status.textContent='Choose a .zip or enter a GitHub URL.';return;}
  const fd=new FormData();if(picked)fd.append('file',picked);else fd.append('github_url',u);
  go.disabled=true;status.textContent='Scanning… (Joern parse can take a few minutes)';
  try{
    const r=await fetch('/scan',{method:'POST',body:fd});const data=await r.json();
    if(!r.ok){status.innerHTML='';results.innerHTML='<pre class="err">'+(data.detail||('HTTP '+r.status))+'</pre>';return;}
    render(data);
  }catch(e){status.innerHTML='';results.innerHTML='<pre class="err">'+e+'</pre>';}
  finally{go.disabled=false;}
};
function esc(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function render(d){
  const n=(d.findings||[]).length;
  status.innerHTML='scan <code>'+esc(d.scan_id.slice(0,12))+'</code> · '+d.nodes+' nodes / '+d.edges+' edges · '+
    (n?('<b class="'+(n?'':'ok')+'">'+n+' finding'+(n>1?'s':'')+'</b>'):'<span class="ok">no findings</span>');
  results.innerHTML=(d.findings||[]).map(f=>'<div class="finding"><h3>'+esc(f.finding_type)+'</h3>'+
    '<div class="meta">confidence '+esc(f.confidence)+' · provenance '+esc(f.provenance)+' · '+esc(f.verdict_query_version)+'</div>'+
    '<ul>'+(f.evidence||[]).map(e=>'<li>'+esc(e)+'</li>').join('')+'</ul></div>').join('');
}
</script></main></body></html>"""
