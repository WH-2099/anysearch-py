# Recorded AnySearch responses

`responses.json` contains REST and MCP responses captured from `https://api.anysearch.com`.
The top-level capture date is 2026-10-28.
Later samples have their own `captured_at` fields.
`mcp_tools.json` records the protocol version and server identity from `initialize` and the names, schemas and annotations from `tools/list` on 2026-12-16.
Each response records the operation, authentication mode, HTTP status, selected response headers, and body.

The samples cover search in JSON and Markdown, extraction, domain discovery, batch search, scoring, invalid credentials, invalid arguments, and an unknown MCP tool.
Captured credentials are redacted and request IDs are retained to verify error metadata.
The local MCP transport tests substitute the JSON-RPC ID so it matches each outgoing request.
Extraction content includes redacted example API keys from the public README.

Each sample reflects the service behavior on its capture date.
The 2026-12-16 REST samples include the full `GET /v1/domains` directory and `GET /v1/sub-domains?domain=code`.
The unknown domain sample returned HTTP 400 for `domain=unknown`.
The Markdown sample used `general.realtime` and returned empty `published_at` and `metadata` strings.
The PDF extraction sample used W3C's public dummy PDF.
The invalid-key samples returned HTTP 401 in REST and HTTP 200 with `isError: true` in MCP.
The partial batch sample has two metadata IDs and reports a missing `agriculture.stats` parameter in the second text section.
Only the successful section includes a YAML feedback ID.
The score sample records the service's queue acknowledgment.

To refresh the samples, call the same public endpoints with explicit authorization, retain only response metadata and bodies, redact credentials, and review the diff before committing.
Do not record request authorization headers or copy `.env` into fixtures.
Run the default test suite after refreshing, then use `--live=all` to compare current service behavior.
