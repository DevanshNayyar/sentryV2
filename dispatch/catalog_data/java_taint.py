"""Java Tier-2 taint SOURCES + SINKS. Moved verbatim from taint_catalog (behavior-preserving,
G-CATALOG-DATA-SPLIT). ``dangerous_arg`` is the injection argument index (Joern: 0=receiver); a
flow into any OTHER argument (e.g. a parameterized query's bound-params slot) is not dangerous.
Each ``dangerous_arg`` was verified against a real javasrc capture (fixtures/java_tier2_gold/)."""
from dispatch.taint_catalog import TaintSinkSpec

# Attacker-controlled taint SOURCES (HTTP request parameters and their families).
SOURCES = frozenset({
    "java.util.Map.get",
    "javax.servlet.http.HttpServletRequest.getParameter",
})

SINKS = {
    # SQLi — the SQL string (arg 1); the bound-params array (arg 2) is safe.
    "org.springframework.jdbc.core.JdbcTemplate.query": TaintSinkSpec(dangerous_arg=1),
    # SQLi — JdbcTemplate.queryForObject(sql, rowType/args): the SQL string is arg 1 (spec
    # 2026-07-07 §3, mfn head verified). The Spring param-source gold reaches THIS sink.
    "org.springframework.jdbc.core.JdbcTemplate.queryForObject": TaintSinkSpec(dangerous_arg=1),
    # command injection — the command string.
    "java.lang.Runtime.exec": TaintSinkSpec(dangerous_arg=1),
    # path traversal — the path string.
    "java.nio.file.Paths.get": TaintSinkSpec(dangerous_arg=1),
    # open redirect — the redirect target URL.
    "javax.servlet.http.HttpServletResponse.sendRedirect": TaintSinkSpec(dangerous_arg=1),
    # reflected XSS — the value written to the response.
    "java.io.PrintWriter.write": TaintSinkSpec(dangerous_arg=1),
    # LDAP injection — the search FILTER (arg 2); the base DN (arg 1) is not the injection point.
    "javax.naming.directory.DirContext.search": TaintSinkSpec(dangerous_arg=2),
}
