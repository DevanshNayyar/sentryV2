"""
Doc 21 §7 L4 — GraphQL cross-service channel-recovery detector (xsvc.graphql unit).

The GraphQL twin of `xsvc_http` / `xsvc_grpc` / `xsvc_kafka`. Where the HTTP detector
recovers the `"<METHOD> <route>"` channel a client call targets, the gRPC detector the
`"<package.Service>/<Method>"` rpc, and the Kafka detector the topic, this recovers the
GraphQL channel_id a client operation targets — the `"<operation>.<field>"` pair
(operation type × root field, e.g. `mutation.charge`). The Correlator
(`collectors/correlate.py::correlate_calls`) then draws the cross-service `CALLS_ENDPOINT`
edge iff a call's recovered channel equals an Endpoint's (Doc 21 §7), letting the flagship
reachability walk cross the client→resolver boundary with no new traversal logic.

It is a pure detector — it returns inert channel strings and writes NOTHING (no node, no
edge, and NEVER a Finding — CLAUDE.md §0). The graph write is the Correlator's job, through
`framework.py` (normalize-before-write). Keeping recovery separate from emission is what lets
ONE Correlator stitch every protocol's channels with no per-protocol write logic (I4).

Why the channel is operation × field, not the field alone. A GraphQL schema roots the same
field name under different operation types (`Query.charge` reads, `Mutation.charge` writes)
to distinct resolvers, so `mutation charge` and `query charge` are different destinations.
The channel therefore carries BOTH halves, and a client call and a resolver correlate iff
their operation type AND root field agree.

The two sides carry different signal, so they recover differently and honestly (the unit's
task, verbatim: "recover GraphQL channel_id (operation/field) from client + resolver"):
  * the CLIENT SIDE is raw call source (a `CpgCall.code`): the operation type and root field
    are RECOVERED by PARSING the GraphQL document the client executes
    (`client.execute('mutation { charge(...) }')`, `gql("query { me { id } }")`), never read
    off a pre-parsed field — exactly as `xsvc_http` parses the verb+URL and `xsvc_grpc` the
    method out of the call source rather than trusting a field a caller might have pre-filled.
    The document is authoritative: a stale `operation`/`field` hint disagreeing with what the
    code actually executes is ignored in favour of the parsed document (`{ refund }` recovers
    `refund` regardless of a `field="charge"` hint) — the honest reading of what is invoked;
  * the RESOLVER SIDE is already a structured, recovered fact (a resolver/route detector
    produced the Endpoint's `operation`+`field`), so it reads them from its canonical fields.
Both sides are funneled through the ONE `_graphql_channel` normalizer, so "same operation/
field" always produces byte-equal channel strings and "different field" always produces a
mismatch.

A call whose `code` carries no recognizable GraphQL document, or a document with no root
field, recovers NO channel (returns None) — an honest absence that never matches, rather than
a guessed channel. `correlate_walk` treats a None channel as un-correlatable.

Both polarities (§1.4): a client executing the SAME operation/field the resolver exposes
recovers the matching channel and FIRES across the boundary to the sink; a client executing a
DIFFERENT field recovers a non-matching channel and stays SILENT. A constant-channel cheat
fails the SILENT case (it would match everything), which is exactly what the G-XSVC-GRAPHQL
gate's field-mismatch polarity guards against; sabotaging the field-parse turns the SILENT
case into a false FIRE (RED), and dropping the recovery breaks the FIRE case (RED) — the
document parse is load-bearing.
"""
from __future__ import annotations

import re

# GraphQL channels a call/endpoint may be stamped with by the inventory. `graphql` is the
# concrete spelling, `gql` a common alias; an absent kind is tolerated (single-protocol scans).
# A non-GraphQL kind recovers no channel.
_GRAPHQL_KINDS = frozenset({"graphql", "gql"})

# The three GraphQL operation types. An operation whose leading keyword is none of these — and
# which is not the anonymous shorthand `{ ... }` (an implicit `query`) — is not a GraphQL
# operation and recovers no channel.
_OPERATION_TYPES = frozenset({"query", "mutation", "subscription"})

# A leading operation keyword: `query` / `mutation` / `subscription` at the start of the doc.
_OP_KEYWORD = re.compile(r"^\s*(query|mutation|subscription)\b")
# A GraphQL name token (used for the operation name, the root field, and an alias).
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _string_literals(code: str) -> list[str]:
    """Every string literal in a source fragment, in order, handling the triple-quoted forms
    (`'''...'''` / `\"\"\"...\"\"\"`) a `gql(...)` document commonly uses as well as the plain
    single/double quote. A GraphQL document contains `{ }` and colons but no *unescaped* quote
    of the wrapping kind, so a whole-literal scan captures the document intact. This is the
    GraphQL analogue of the sibling detectors' `_STRING_LITERAL` regex, widened for triples."""
    literals: list[str] = []
    i, n = 0, len(code)
    while i < n:
        ch = code[i]
        if ch in "'\"":
            triple = code[i:i + 3]
            if triple in ("'''", '"""'):
                end = code.find(triple, i + 3)
                if end == -1:
                    break
                literals.append(code[i + 3:end])
                i = end + 3
            else:
                end = code.find(ch, i + 1)
                if end == -1:
                    break
                literals.append(code[i + 1:end])
                i = end + 1
        else:
            i += 1
    return literals


def _extract_document(code: str | None) -> str | None:
    """Pick the GraphQL document out of a client call's source. The document is the first
    string-literal argument that is GraphQL-shaped: it contains a selection set (`{`) and
    begins with an operation keyword or the anonymous shorthand `{`. A non-GraphQL literal
    (a URL, a variable-map key) is skipped, so a call with no document recovers None."""
    if not code:
        return None
    for lit in _string_literals(code):
        s = lit.strip()
        if "{" in s and (s.startswith("{") or _OP_KEYWORD.match(s)):
            return lit
    return None


def _parse_document(document: str | None) -> tuple[str, str] | None:
    """Parse (operation_type, root_field) out of a GraphQL document.

    Recovers the operation type from the leading keyword — defaulting to `query` for the
    anonymous shorthand `{ ... }` (a bare selection set is a query per the GraphQL spec) — and
    the root field as the first field name inside the operation's selection set. The operation
    name and variable definitions between the keyword and the `{` are skipped (we jump to the
    first `{`); a leading `alias:` on the root field is unwrapped to the real field name. Both
    are RECOVERED by parsing, never read off a pre-parsed hint. Returns None when the fragment
    is not a GraphQL operation or has no root field — an honest absence, not a guessed field."""
    if not document:
        return None
    s = document.strip()
    kw = _OP_KEYWORD.match(s)
    if kw:
        operation = kw.group(1)
        rest = s[kw.end():]
    elif s.startswith("{"):
        operation = "query"  # anonymous shorthand — a bare selection set is a query
        rest = s
    else:
        return None
    brace = rest.find("{")
    if brace == -1:
        return None
    inner = rest[brace + 1:]
    first = _NAME.search(inner)
    if not first:
        return None
    field = first.group(0)
    after = inner[first.end():].lstrip()
    if after.startswith(":"):  # the first name was an alias — the real field follows the colon
        real = _NAME.search(after[1:])
        if not real:
            return None
        field = real.group(0)
    return operation, field


def _graphql_channel(operation: str | None, field: str | None) -> str | None:
    """The ONE GraphQL channel_id builder used by BOTH sides: `"<operation>.<field>"` with the
    operation type lower-cased. Returns None if either half is missing/empty or the operation is
    not a valid GraphQL operation type, so an incomplete or non-GraphQL signal recovers no
    channel (an honest non-match) rather than a partial one. Funneling both sides here is what
    guarantees format agreement on a true match."""
    if operation is None or field is None:
        return None
    op = operation.strip().lower()
    fld = field.strip()
    if op not in _OPERATION_TYPES or not fld:
        return None
    return f"{op}.{fld}"


def recover_call_channel(call: dict) -> str | None:
    """Recover the GraphQL channel_id an outbound client CpgCall targets, from its `code`.

    call: a canonical CpgCall dict (a GraphQL client execute), with `code` the call source
          (carrying the executed GraphQL document), optionally `kind`.
    returns: `"<operation>.<field>"` when the call carries a recognizable GraphQL document with
             a root field (operation type + field PARSED from the document); None otherwise
             (no document, or no root field) — an honest absence that never correlates, never a
             guessed channel.
    """
    if call.get("kind") not in (None, *_GRAPHQL_KINDS):
        return None
    parsed = _parse_document(_extract_document(call.get("code", "")))
    if parsed is None:
        return None
    operation, field = parsed
    return _graphql_channel(operation, field)


def recover_endpoint_channel(endpoint: dict) -> str | None:
    """Recover the GraphQL channel_id an inbound (resolver) Endpoint exposes, from its fields.

    endpoint: a recovered/declared GraphQL Endpoint dict (a resolver/route detector already
              parsed which operation/field it serves) with `operation` + `field`, optionally
              `kind`.
    returns: `"<operation>.<field>"` — the SAME shape recover_call_channel produces, so a client
             call and this resolver correlate iff their operation type AND root field agree. None
             for a non-GraphQL endpoint or one missing an operation/field.
    """
    if endpoint.get("kind") not in (None, *_GRAPHQL_KINDS):
        return None
    return _graphql_channel(endpoint.get("operation"), endpoint.get("field"))
