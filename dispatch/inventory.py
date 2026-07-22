"""dispatch/inventory.py — L0 discovery (control plane, Doc 23 Task 2; INTERFACES I1).

The scan front door's FIRST step: turn a resolved repo tree into a deterministic
``Inventory`` profile — which languages are present, which third-party dependencies are
declared, and which services the tree decomposes into. Dispatch (L1) consumes this and
never re-derives it (INTERFACES I1: "Presence + role drives selection, not LOC share").

The Wall (CLAUDE.md §0): every field here is a TOOL-produced fact, never an LLM judgment.
Languages come from a deterministic source-file census (or ``tokei`` when installed);
dependencies come from Syft's SBOM (or a deterministic manifest parse when Syft is
unavailable). Nothing is invented: an EMPTY tree yields empty ``languages`` and
``dependencies`` — no phantoms. Because the census is data-driven, hard-coding a language
would make the empty-dir polarity fail (the falsification the gate pins).

This layer emits NO graph node and NO verdict — the inventory is the JSON profile that L1
reads to CHOOSE collectors; the collectors (L2) are the ones that later cross
``framework.py`` under the one ``scan_id``. So ``framework.py`` is intentionally not
invoked here (mirrors ``dispatch/driver.py`` / cp.scan-frontdoor).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Language census — deterministic source-file → language mapping.
# Counting files/lines by extension is a mechanical tool fact (what tokei does),
# not interpretation. Kept in sync in spirit with the Joern frontends the router
# can dispatch to, but the census is engine-independent.
# ---------------------------------------------------------------------------
_EXT_LANG: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".go": "go",
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".rb": "ruby",
    ".php": "php",
    ".rs": "rust",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".scala": "scala",
    ".swift": "swift",
}

# Directories that never hold first-party source we scan (vendored / VCS / build /
# virtualenv). Skipping them keeps the census a fact about the repo, not its deps.
_SKIP_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        ".mypy_cache",
        ".pytest_cache",
        ".tox",
        "vendor",
        "dist",
        "build",
        ".idea",
        ".gradle",
        "target",
    }
)


@dataclass(frozen=True)
class Inventory:
    """The deterministic L0 profile (INTERFACES I1). Every fact carries ``scan_id``
    (the partition key, Doc 2 §5) and a ``provenance``. Frozen: L0 facts do not mutate
    downstream — L1 reads them to choose collectors."""

    scan_id: str = ""
    languages: list[dict] = field(default_factory=list)
    dependencies: list[dict] = field(default_factory=list)
    services: list[dict] = field(default_factory=list)

    def as_profile(self) -> dict:
        """The INTERFACES I1 JSON view L1 consumes."""
        return {
            "scan_id": self.scan_id,
            "languages": self.languages,
            "dependencies": self.dependencies,
            "services": self.services,
        }


# ---------------------------------------------------------------------------
# Languages
# ---------------------------------------------------------------------------
def _census_languages(root: str) -> dict[str, tuple[int, int]]:
    """Deterministic walk: language -> (file_count, line_count). Data-driven — an empty
    tree returns ``{}`` (no phantom language). This is the tokei-free fallback and also
    the reliable path in a CI where tokei is not installed."""
    tally: dict[str, list[int]] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        # prune skip-dirs in place so os.walk does not descend into them
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            ext = os.path.splitext(name)[1].lower()
            lang = _EXT_LANG.get(ext)
            if lang is None:
                continue
            path = os.path.join(dirpath, name)
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                    loc = sum(1 for _ in fh)
            except OSError:
                continue
            slot = tally.setdefault(lang, [0, 0])
            slot[0] += 1
            slot[1] += loc
    return {lang: (c, loc) for lang, (c, loc) in tally.items()}


def _detect_languages(root: str, scan_id: str) -> list[dict]:
    """Language facts. Directly observing source files is ``proven`` provenance (Doc 2
    §2.5 spirit — an observed fact, not a manifest claim). ``share`` is the file-count
    fraction (INTERFACES I1). Deterministic order: by descending file count then name."""
    census = _census_languages(root)
    total_files = sum(c for c, _ in census.values())
    facts: list[dict] = []
    for lang, (files, loc) in sorted(census.items(), key=lambda kv: (-kv[1][0], kv[0])):
        facts.append(
            {
                "name": lang,
                "loc": loc,
                "share": round(files / total_files, 6) if total_files else 0.0,
                "provenance": "proven",
                "scan_id": scan_id,
            }
        )
    return facts


# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------
def _ecosystem_from_purl(purl: str) -> str | None:
    """pkg:pypi/flask@3.0.0 -> 'pypi' (mirrors collectors/syft_sbom._ecosystem)."""
    if not purl.startswith("pkg:"):
        return None
    return purl[len("pkg:") :].split("/", 1)[0].split("@", 1)[0] or None


def _version_from_purl(purl: str) -> str | None:
    _, _, tail = purl.partition("@")
    return tail.split("?", 1)[0] or None


def _syft_dependencies(root: str, scan_id: str) -> list[dict] | None:
    """Drive Syft (the design's SBOM tool) over the tree and normalize its CycloneDX
    components to dependency facts. Returns ``None`` (not ``[]``) when Syft is
    unavailable / errors / times out, so the caller can fall back to a deterministic
    manifest parse; returns ``[]`` when Syft ran and found no packages."""
    syft = shutil.which("syft")
    if syft is None:
        return None
    try:
        proc = subprocess.run(
            [syft, "scan", f"dir:{root}", "-o", "cyclonedx-json", "-q"],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    try:
        sbom = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None

    facts: list[dict] = []
    for comp in sbom.get("components", []):
        purl = comp.get("purl")
        if not purl:
            continue  # a non-package entry (file/OS); no purl to key on
        # Provenance: a package cataloged from a declared manifest/lockfile is
        # ``declared``; one recovered from a shipped binary is ``inferred`` (Doc 2 §2.5;
        # matches collectors/syft_sbom). Never ``proven`` — Syft asserts presence.
        ev = comp.get("evidence", {}).get("identity", {})
        methods = ev.get("methods") or []
        technique = methods[0].get("technique") if methods and methods[0].get("technique") else None
        provenance = "declared" if technique in (None, "manifest-analysis") else "inferred"
        facts.append(
            {
                "name": comp.get("name"),
                "version": comp.get("version") or _version_from_purl(purl),
                "ecosystem": _ecosystem_from_purl(purl),
                "purl": purl,
                "provenance": provenance,
                "scan_id": scan_id,
            }
        )
    return facts


# Manifest parsers (deterministic fallback / offline path). Each returns declared deps
# {name, version, ecosystem} from a single manifest file. A manifest is a DECLARED source
# of truth, so provenance is ``declared`` (Doc 2 §2.5).
def _parse_requirements_txt(path: str) -> list[dict]:
    deps: list[dict] = []
    try:
        lines = open(path, "r", encoding="utf-8", errors="ignore").read().splitlines()
    except OSError:
        return deps
    for raw in lines:
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue  # comment, blank, or a pip option line (-r, --hash, ...)
        # name[extras](==|>=|<=|~=|!=|<|>)version — we only need name + pinned version
        name = line
        version = None
        for op in ("==", ">=", "<=", "~=", "!=", "<", ">"):
            if op in line:
                name, _, version = line.partition(op)
                version = version.strip() or None
                break
        name = name.split("[", 1)[0].strip()
        if name:
            deps.append({"name": name, "version": version, "ecosystem": "pypi"})
    return deps


def _parse_package_json(path: str) -> list[dict]:
    deps: list[dict] = []
    try:
        data = json.loads(open(path, "r", encoding="utf-8", errors="ignore").read())
    except (OSError, json.JSONDecodeError):
        return deps
    for section in ("dependencies", "devDependencies"):
        for name, version in (data.get(section) or {}).items():
            deps.append({"name": name, "version": str(version), "ecosystem": "npm"})
    return deps


def _parse_go_mod(path: str) -> list[dict]:
    """Parse a go.mod ``require`` (single line or block) into declared deps. The Go
    ecosystem names a module by its full import path (``github.com/gin-gonic/gin``); the
    canonical dependency ``name`` is the last path segment (``gin``), with the full module
    preserved in the ``purl`` (``pkg:golang/<module>@<version>``) — same normalization the
    purl-module bridge expects. Deterministic; ``//`` comments (incl. ``// indirect``)
    stripped."""
    deps: list[dict] = []
    try:
        text = open(path, "r", encoding="utf-8", errors="ignore").read()
    except OSError:
        return deps
    in_block = False
    for raw in text.splitlines():
        line = raw.strip()
        if "//" in line:  # strip inline comment (e.g. "// indirect")
            line = line[: line.index("//")].strip()
        if not line:
            continue
        if line.startswith("require") and line.rstrip().endswith("("):
            in_block = True
            continue
        if in_block:
            if line == ")":
                in_block = False
                continue
            parts = line.split()
        elif line.startswith("require "):
            parts = line[len("require "):].split()
        else:
            continue
        if len(parts) >= 2:
            module, version = parts[0], parts[1]
            deps.append(
                {
                    "name": module.rsplit("/", 1)[-1],
                    "version": version,
                    "ecosystem": "go",
                    "purl": f"pkg:golang/{module}@{version}",
                }
            )
    return deps


# manifest filename -> parser
_MANIFEST_PARSERS = {
    "requirements.txt": _parse_requirements_txt,
    "package.json": _parse_package_json,
    "go.mod": _parse_go_mod,
}


def _attribute_service(dirpath: str, svc_roots: list[tuple[str, str]]) -> str | None:
    """Which declared service owns a manifest at ``dirpath``: the service whose
    ``root_path`` is the longest prefix of the manifest's directory. ``None`` when the
    manifest lives outside every service root (a repo-level manifest)."""
    d = os.path.abspath(dirpath)
    best: str | None = None
    best_len = -1
    for sroot, sname in svc_roots:
        sr = os.path.abspath(sroot)
        if (d == sr or d.startswith(sr + os.sep)) and len(sr) > best_len:
            best_len, best = len(sr), sname
    return best


def _manifest_dependencies(
    root: str, scan_id: str, svc_roots: list[tuple[str, str]] | None = None
) -> list[dict]:
    """Deterministic manifest parse: walk for known manifests and parse them. A manifest
    is a DECLARED source of truth (provenance ``declared``, Doc 2 §2.5). Empty tree ->
    ``[]`` (no phantom dependency). When ``svc_roots`` is given (a multi-service
    decomposition), each dep is attributed to the owning service via ``service`` — the
    handle the router matches on (INTERFACES I1; router ``_service_dependencies``). A
    single-service (``roots`` fallback) profile passes ``None`` and carries no handle, so
    the narrow behavior is byte-for-byte unchanged."""
    facts: list[dict] = []
    seen: set[tuple[str, str | None, str, str | None]] = set()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            parser = _MANIFEST_PARSERS.get(name)
            if parser is None:
                continue
            service = _attribute_service(dirpath, svc_roots) if svc_roots else None
            for dep in parser(os.path.join(dirpath, name)):
                key = (dep["name"].lower(), dep.get("version"), dep["ecosystem"], service)
                if key in seen:
                    continue
                seen.add(key)
                fact = {
                    "name": dep["name"],
                    "version": dep.get("version"),
                    "ecosystem": dep["ecosystem"],
                    "provenance": "declared",
                    "scan_id": scan_id,
                }
                if dep.get("purl"):
                    fact["purl"] = dep["purl"]
                if service is not None:
                    fact["service"] = service
                facts.append(fact)
    return facts


# Ecosystems our deterministic manifest parsers own canonically (canonical short names +
# service attribution). Syft is unioned in ONLY for ecosystems outside this set, so it
# broadens coverage (Cargo, Gemfile, Maven, …) without overwriting our canonical names —
# e.g. Syft would name the Go dep ``github.com/gin-gonic/gin`` (full module path), not the
# canonical ``gin``, so we let the go.mod parser own it.
_MANIFEST_ECOSYSTEMS: frozenset[str] = frozenset({"pypi", "npm", "go", "golang"})


def _detect_dependencies(root: str, scan_id: str, services: list[dict]) -> list[dict]:
    """Discover declared dependencies. The deterministic per-service manifest parse is
    authoritative (canonical names + service attribution); Syft is unioned in only for
    ecosystems we do not hand-parse, so it adds breadth but never injects a non-canonical
    name or phantom for a covered ecosystem. Either way the facts are tool-produced, never
    judged (the Wall). Empty tree -> ``[]`` (no phantoms)."""
    declarative = [
        s for s in services if s.get("provenance") == "declared" and s.get("root_path")
    ]
    svc_roots = [(s["root_path"], s["name"]) for s in declarative] or None
    facts = _manifest_dependencies(root, scan_id, svc_roots)

    seen = {((d.get("ecosystem") or "").lower(), (d.get("name") or "").lower()) for d in facts}
    for dep in _syft_dependencies(root, scan_id) or []:
        eco = (dep.get("ecosystem") or "").lower()
        if eco in _MANIFEST_ECOSYSTEMS:
            continue  # canonically owned by a manifest parser
        key = (eco, (dep.get("name") or "").lower())
        if key in seen:
            continue
        seen.add(key)
        facts.append(dep)
    return facts


# ---------------------------------------------------------------------------
# Services — decompose the tree into scannable units.
#
# Precedence: a DECLARED decomposition (docker-compose / k8s workloads) wins; a compose
# file names the services and points each at its build context (a first-party source
# root), so this is an observed declaration, not a guess (provenance ``declared``). With
# no declaration, a code-bearing tree is ONE service rooted at ``root`` (the ``roots``
# fallback = the narrow-spine behavior, provenance ``inferred``). An empty tree yields no
# service — no phantom, both polarities.
# ---------------------------------------------------------------------------
_COMPOSE_FILES: frozenset[str] = frozenset(
    {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
)

# Kubernetes workload kinds that stand for a runnable service (a Service/ConfigMap/etc. is
# not itself a code unit). Best-effort fallback — compose takes precedence.
_K8S_WORKLOAD_KINDS: frozenset[str] = frozenset(
    {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob", "ReplicaSet", "Pod", "Rollout"}
)


def _primary_language(subtree_root: str) -> str | None:
    """The dominant language of a service subtree (census top by file count, then name).
    ``None`` when the subtree bears no recognized source."""
    census = _census_languages(subtree_root)
    if not census:
        return None
    return sorted(census.items(), key=lambda kv: (-kv[1][0], kv[0]))[0][0]


def _service_fact(name: str, root_path: str, scan_id: str, key: str) -> dict:
    """A declared service fact (INTERFACES I1). ``service_id`` is the deterministic
    partition handle (Doc 2 §5.3 spirit); re-scans of the same tree get the same id."""
    return {
        "service_id": hashlib.sha1(f"{scan_id}|{key}".encode("utf-8")).hexdigest()[:16],
        "name": str(name),
        "root_path": os.path.abspath(root_path),
        "primary_language": _primary_language(root_path),
        "provenance": "declared",
        "scan_id": scan_id,
    }


def _compose_services(root: str, scan_id: str) -> list[dict]:
    """Decompose via docker-compose: each ``services:`` entry with a build context is a
    first-party service rooted at that context. Image-only services (no build context, or
    a context that is not a real dir) are skipped — we inventory services we can actually
    scan, never a phantom. Requires PyYAML; without it we degrade to the ``roots``
    fallback rather than mis-parse."""
    try:
        import yaml
    except Exception:
        return []
    services: list[dict] = []
    seen: set[str] = set()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            if name not in _COMPOSE_FILES:
                continue
            try:
                with open(os.path.join(dirpath, name), "r", encoding="utf-8", errors="ignore") as fh:
                    data = yaml.safe_load(fh)
            except Exception:
                continue
            if not isinstance(data, dict) or not isinstance(data.get("services"), dict):
                continue
            for sname, spec in data["services"].items():
                if not isinstance(spec, dict):
                    continue
                build = spec.get("build")
                ctx = build if isinstance(build, str) else (build or {}).get("context") if isinstance(build, dict) else None
                if not ctx:
                    continue  # image-only service: no first-party source to scan
                sroot = os.path.normpath(os.path.join(dirpath, ctx))
                if not os.path.isdir(sroot) or sname in seen:
                    continue
                seen.add(str(sname))
                services.append(_service_fact(sname, sroot, scan_id, key=sroot))
    return services


def _k8s_services(root: str, scan_id: str) -> list[dict]:
    """Fallback decomposition via Kubernetes workload manifests: each workload's
    ``metadata.name`` is a service rooted at the manifest's directory (best-effort — k8s
    does not point at source). Compose takes precedence; used only when no compose file
    decomposes the tree."""
    try:
        import yaml
    except Exception:
        return []
    services: list[dict] = []
    seen: set[str] = set()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            if not name.endswith((".yaml", ".yml")) or name in _COMPOSE_FILES:
                continue
            try:
                with open(os.path.join(dirpath, name), "r", encoding="utf-8", errors="ignore") as fh:
                    docs = list(yaml.safe_load_all(fh))
            except Exception:
                continue
            for doc in docs:
                if not isinstance(doc, dict) or doc.get("kind") not in _K8S_WORKLOAD_KINDS:
                    continue
                sname = (doc.get("metadata") or {}).get("name")
                if not sname or sname in seen:
                    continue
                seen.add(str(sname))
                services.append(_service_fact(sname, dirpath, scan_id, key=f"k8s|{sname}"))
    return services


def _detect_services(root: str, scan_id: str, languages: list[dict]) -> list[dict]:
    """Decompose ``root`` into services. Declared decomposition (compose, then k8s) wins;
    otherwise a code-bearing tree is ONE service (``roots`` fallback). Empty tree -> no
    service (no phantom)."""
    services = _compose_services(root, scan_id) or _k8s_services(root, scan_id)
    if services:
        return sorted(services, key=lambda s: s["name"])
    # roots fallback (narrow spine): the whole tree is one service. Provenance
    # ``inferred`` — a single-service assumption over directory structure, not an observed
    # declaration (Doc 2 §2.5). No source -> no service.
    if not languages:
        return []
    service_id = hashlib.sha1(f"{scan_id}|{root}".encode("utf-8")).hexdigest()[:16]
    return [
        {
            "service_id": service_id,
            "name": os.path.basename(os.path.abspath(root)) or "root",
            "root_path": os.path.abspath(root),
            "primary_language": languages[0]["name"],
            "provenance": "inferred",
            "scan_id": scan_id,
        }
    ]


def inventory(root: str, scan_id: str) -> Inventory:
    """Discover the deterministic L0 profile of ``root`` for scan ``scan_id`` (INTERFACES
    I1). Tool-produced facts only; an empty/non-existent tree yields empty languages and
    dependencies (no phantoms)."""
    if not root or not os.path.isdir(root):
        # A non-directory target is not a fact source — return an empty profile rather
        # than inventing anything (fail-safe, mirrors the fail-closed L0 contract).
        return Inventory(scan_id=scan_id)
    languages = _detect_languages(root, scan_id)
    services = _detect_services(root, scan_id, languages)
    dependencies = _detect_dependencies(root, scan_id, services)
    return Inventory(
        scan_id=scan_id,
        languages=languages,
        dependencies=dependencies,
        services=services,
    )
