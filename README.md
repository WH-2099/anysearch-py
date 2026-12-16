# anysearch-py

Typed Python clients for AnySearch.

`Client` and `AsyncClient` call the REST Web API.
`MCPClient` and `AsyncMCPClient` discover and call tools on the hosted MCP endpoint.
All clients share Pydantic models, validation, and serialization logic.

| Python method | REST endpoint or MCP method | Result |
| --- | --- | --- |
| `search` | `POST /v1/search` | Results and search timing |
| `get_domains` | `GET /v1/domains` | Domain names, descriptions and capability counts |
| `get_sub_domains` | `GET /v1/sub-domains` | Tags and parameter definitions for the requested domains |
| `extract` | `POST /v1/extract` | Original URL, title and content |
| `list_tools` | `tools/list` at `POST /mcp` | Tool definitions, JSON Schemas and annotations |
| `call_tool` | `tools/call` at `POST /mcp` | Content blocks, structured content and metadata |
| MCP `search`, `batch_search`, `extract`, `get_sub_domains`, `score` | Named tools via `tools/call` | The text returned by the tool |

Requires Python 3.14 or newer.
Omit `api_key` for anonymous access or create a key in the [AnySearch console](https://www.anysearch.com/console/api-keys).

On 2026-12-16, anonymous and authenticated requests returned the same 17 REST domains and 39 tags.
MCP `initialize` identified `anysearch-mcp-server` version `1.0.0` and negotiated protocol `2025-11-25`.
`tools/list` advertised five tools, including `score`. [REST reference](https://www.anysearch.com/docs/api-endpoints) · [MCP setup](https://www.anysearch.com/docs/mcp-install)

## Install

```bash
uv add anysearch-py
```

## REST Search

```python
from anysearch_py import Client, SearchTag

with Client(api_key="YOUR_ANYSEARCH_API_KEY") as client:
    response = client.search(
        "Python 3.15 new features",
        tag=SearchTag.CODE_DOC,
        params={"library": "python"},
    )

print(response.data.results[0].url)
```

`max_results` must be an integer from 1 to 10.
Pass `params` as a mapping, such as a Python dictionary.
Result titles may be empty, and `snippet` and `content` may be `None` when unavailable.
`published_at` preserves the source string, including absolute timestamps, relative times and empty strings.
An omitted publication time becomes `None`.
Each result's `metadata` is separate from the counts and timing in `response.data.metadata`.
`output_format="markdown"` puts Markdown in result content inside the JSON response.
`zone` accepts `cn` or `intl`, and `language` accepts a preferred language such as `en` or `zh-CN`.

Omit `tag` for a standard web search or pass `tag=SearchTag.GENERAL_REALTIME` for recent news.
Use `SearchTag.CODE_QA` to search GitHub issues and discussions.
For example, `params={"library": "pytest-dev/pytest", "precision": True}` scopes the search and asks for a `read_id` in the result content.
To read the full thread, call the same tag with a nonempty query such as `"continue"` and `params={"read_id": read_id}`.

## REST Domain Discovery

Use `get_domains()` to list available domains, then request tags and parameter definitions for the ones you need.

```python
from anysearch_py import Client, Domain

with Client(api_key="YOUR_ANYSEARCH_API_KEY") as client:
    directory = client.get_domains()
    for item in directory.data.domains:
        print(item.domain, item.description, item.sub_domain_count)

    response = client.get_sub_domains(domains=[Domain.CODE, Domain.FINANCE])

for domain in response.data.domains:
    for capability in domain.sub_domains:
        print(capability.sub_domain, capability.params)
```

The SDK sends repeated `domain` query parameters for multiple domains.
Parameter definitions contain a description, a required flag and an optional display order.
Read the description for conditions that depend on another parameter.
The live service returned HTTP 400 for an unknown domain.
Both discovery responses include directory version information when available. [Domains](https://www.anysearch.com/docs/api-endpoints/v1-domains) · [Sub-domains](https://www.anysearch.com/docs/api-endpoints/v1-sub-domains)
REST search accepts discovered `domain.sub_domain` strings as well as `SearchTag` values.

## REST Extraction

```python
from anysearch_py import Client

with Client(api_key="YOUR_ANYSEARCH_API_KEY") as client:
    response = client.extract("https://example.com")

print(response.data.title)
print(response.data.content)
```

Pass a public HTTP or HTTPS URL for HTML, plain text, JSON, Markdown or PDF.
On 2026-12-16, both REST and MCP extracted text from [W3C's test PDF](https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf).
REST also returned XML, CSV, TSV, YAML and raw wiki markup as text.
The REST request body is limited to 16 KiB of UTF-8 JSON.
The service keeps the submitted URL after redirects.
Treat `content` as text because long documents may be truncated without a marker.
Both REST and MCP returned the first 50,000 characters of a [130,899-character JSON document](https://pypi.org/pypi/pydantic-core/2.50.5/json), and the extracted text failed JSON parsing.

## Async REST Search

```python
import asyncio

from anysearch_py import AsyncClient


async def main() -> None:
    async with AsyncClient(api_key="YOUR_ANYSEARCH_API_KEY") as client:
        response = await client.search("Python 3.15 new features")

    print(response.data.results[0].url)


asyncio.run(main())
```

All four REST methods have the same arguments and response models on `Client` and `AsyncClient`.

## MCP Tools

```python
from anysearch_py import Domain, MCPClient

with MCPClient(api_key="YOUR_ANYSEARCH_API_KEY") as client:
    tools = client.list_tools()
    markdown = client.get_sub_domains(domains=[Domain.FINANCE, Domain.HEALTH])

print([tool.name for tool in tools.tools])
print(markdown)
```

MCP discovery accepts up to five vertical domains.
The server rejects `general` in either selector, so use it directly in search.
A nonempty `domains` list takes precedence over `domain`, and an empty list falls back to the single domain.
Each tool definition exposes its `input_schema`, optional `output_schema` and annotations.
Use a discovered name with `call_tool` and pass `next_cursor` to `list_tools(cursor=...)` if the server returns another page.

## MCP Search

```python
from anysearch_py import Domain, MCPClient, SearchTag

with MCPClient(api_key="YOUR_ANYSEARCH_API_KEY") as client:
    markdown = client.search(
        "Latest Python releases this week",
        domain=Domain.GENERAL,
        sub_domain=SearchTag.GENERAL_REALTIME,
        max_results=5,
    )

print(markdown)
```

Omit the routing fields for standard web queries.
For vertical queries, use the domain, tag and parameters returned by `get_sub_domains`.
The same routes are available for individual queries in `batch_search`.
MCP advertises `max_results` as a JSON number from 1 to 10 with a default of 10.
The SDK preserves the number on the wire.
A live request with `1.5` returned one result.

## MCP Metadata and Feedback

Use `call_tool` to retain structured content and metadata alongside text.
`structured_content` exposes `structuredContent`, and `meta` exposes `_meta`.
Search metadata contains `request_id`.
Batch search accepts 1–5 queries and returns `request_ids` in input order.
Use a list or tuple for `queries` and `domains` to preserve order.
A live batch with a missing required vertical parameter returned the successful sibling and a failure message in the same text block.
Both positions had metadata IDs, and only the successful section contained a feedback ID in its YAML block.

```python
from anysearch_py import MCPClient, ScoreFeedback, SearchArguments

with MCPClient(api_key="YOUR_ANYSEARCH_API_KEY") as client:
    result = client.call_tool(SearchArguments(query="Python 3.15 new features"))
    print(result.text)

    request_id = (result.meta or {}).get("request_id")
    if isinstance(request_id, str):
        client.score([ScoreFeedback(request_id=request_id, score=4)])
```

Choose the score after reviewing the results, from 1 for unusable to 5 for fully answered.
`score` accepts 1–10 feedback entries with integer scores from 1 to 5 and request IDs up to 64 characters.
The server requests feedback for every successful MCP search, including each successful batch query and searches with empty results.
Submit groups of ten and the remainder at the end of the interaction.
With `call_tool(ScoreArguments(...))`, the structured acknowledgment reports how many entries were queued or rejected.
`AsyncMCPClient` provides the same methods as awaitable calls.

## Errors

Passing a single string, mapping or set in place of a query or domain sequence raises `TypeError` before the client sends a request.
For invalid fields within a batch, Pydantic's `ValidationError` includes the zero-based query index, so `queries.2.max_results` refers to the third query.
Non-success HTTP responses raise `HTTPStatusError`, exposing `status`, `code`, `error_code`, `request_id`, `data`, and `headers`.
REST errors inside an HTTP 200 response raise `APIError` with the same business error fields.
Treat request IDs as opaque strings because the recorded responses contain both hyphenated and compact IDs.
MCP errors raise `JSONRPCError`.
Invalid JSON and unexpected response schemas raise `ResponseDecodeError` and `ResponseValidationError`.

HTTP 402 indicates an exhausted quota.
The SDK's default retry policy retries connection failures only.

## Upgrading from 0.4.0 to 0.5.0

The endpoints behind `register_email`, `get_bot_challenge` and `register_bot` returned HTTP 404.
These methods and their registration models have been removed.
[Sign up on the website](https://www.anysearch.com/login?mode=signUp) and get a key from the console.

Replace `Domain.SECURITY` with `Domain.CYBERSECURITY`.
The `SearchTag` enum follows the live REST directory.

| Domain | Removed tags | Newly advertised tags |
| --- | --- | --- |
| Academic | `academic.dataset`, `academic.person` | |
| Business | `business.trade` | |
| Code | | `code.qa` |
| Cybersecurity | `security.*` | `cybersecurity.asset`, `cybersecurity.malware`, `cybersecurity.threat_intel`, `cybersecurity.vuln` |
| Film | `film.torrent` | `film.info` |
| General | | `general.realtime` |
| Intellectual property | `ip.global` | `ip.patent` |

The live `general` directory returned only `general.general` and `general.realtime`.
On 2026-12-16, REST rejected the additional tag `general.self` from the [static directory](https://www.anysearch.com/docs/api-endpoints/v1-sub-domains) with HTTP 400 and `INVALID_TAG`.

## Tests

```bash
just check
uv run pytest --cov=anysearch_py --cov-report=term-missing
```

The default suite runs without credentials or internet access.
It uses `pytest-httpserver` to exercise real HTTP connections for all four clients, recorded service responses for schema checks, and Hypothesis for nested JSON serialization.
Both anonymous and authenticated request headers are checked locally.
The coverage gate requires at least 95% combined statement and branch coverage.

Use `--live` to run the public service tests.

```bash
uv run pytest tests/test_live.py --live=anonymous
uv run pytest tests/test_live.py --live=authenticated
uv run pytest tests/test_live.py --live=all
```

Each mode covers synchronous and asynchronous clients, REST and MCP methods, server validation, and invalid credentials.
Authenticated tests read `ANYSEARCH_API_KEY` from the environment first, then the project `.env` through `python-dotenv`.
Requesting authenticated tests without a key is a configuration error.
Package code never reads `.env`.

Live tests consume service quota and submit score feedback for successful MCP searches.
They require public AnySearch and GitHub raw content access.
Pytest failure reports redact the configured key and credential fields.
Captured responses and their provenance are documented in [tests/fixtures/README.md](tests/fixtures/README.md).
