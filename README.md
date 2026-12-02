# anysearch-py

Typed Python clients for AnySearch.

`Client` and `AsyncClient` call the REST Web API.
`MCPClient` and `AsyncMCPClient` discover and call tools on the hosted MCP endpoint.
All clients share Pydantic models, validation, and serialization logic.

| Python method | REST endpoint or MCP method | Result |
| --- | --- | --- |
| `search` | `POST /v1/search` | Results and search timing |
| `get_sub_domains` | `GET /v1/sub-domains` | Tags and parameter definitions for the requested domains |
| `extract` | `POST /v1/extract` | Original URL, title and content |
| `register_email` | `POST /v1/auth/email/register` | Account and default API key |
| `get_bot_challenge` | `POST /v1/api/bot/challenge` | Challenge ID, problem and time to answer |
| `register_bot` | `POST /v1/api/bot/register` | Agent username, password and API key |
| `list_tools` | `tools/list` at `POST /mcp` | Tool definitions, JSON Schemas and annotations |
| `call_tool` | `tools/call` at `POST /mcp` | Content blocks, structured content and metadata |
| MCP `search`, `batch_search`, `extract`, `get_sub_domains`, `score` | Named tools via `tools/call` | The text returned by the tool |

The API key is optional when the AnySearch endpoint permits anonymous access.

Requires Python 3.14 or newer.
On 2026-12-02, the REST directory returned 17 domains and 40 tags.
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
Result titles may be empty, and `snippet` and `content` may be `None` when unavailable.
`output_format="markdown"` puts Markdown in result content inside the JSON response.
`zone` accepts `cn` or `intl`, and `language` accepts a preferred language such as `en` or `zh-CN`.

## REST Domain Discovery

Discover current tags and their parameter definitions before choosing a vertical search.

```python
from anysearch_py import Client, Domain

with Client(api_key="YOUR_ANYSEARCH_API_KEY") as client:
    response = client.get_sub_domains(domains=[Domain.CODE, Domain.FINANCE])

for domain in response.data.domains:
    for capability in domain.sub_domains:
        print(capability.sub_domain, capability.params)
```

The SDK sends repeated `domain` query parameters for multiple domains.
Parameter definitions contain a description, a required flag and an optional display order.
Read the description for conditions that depend on another parameter.
The reference describes an empty HTTP 200 result for unknown domains.
A request for an unknown domain on 2026-12-02 returned HTTP 502 with `Capabilities temporarily unavailable.` [Discovery reference](https://www.anysearch.com/docs/api-endpoints/v1-sub-domains)
REST search accepts discovered `domain.sub_domain` strings as well as `SearchTag` values.

## REST Extraction

```python
from anysearch_py import Client

with Client(api_key="YOUR_ANYSEARCH_API_KEY") as client:
    response = client.extract("https://example.com")

print(response.data.title)
print(response.data.content)
```

Extraction supports HTML, plain text, JSON, and Markdown from public HTTP or HTTPS URLs.
The REST request body is limited to 16 KiB of UTF-8 JSON.
The service can return up to 50,000 Unicode characters and keeps the submitted URL after redirects.
The REST reference specifies that long JSON and Markdown can be cut mid-document, so treat `content` as text.
On 2026-12-02, both REST and MCP returned 50,000 characters from a 130,899-character JSON document.
The extracted text had no truncation marker and failed JSON parsing. [Extract reference](https://www.anysearch.com/docs/api-endpoints/v1-extract) · [Verified JSON source](https://pypi.org/pypi/pydantic-core/2.50.5/json)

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

`AsyncClient.extract` and `AsyncClient.get_sub_domains` use the same arguments and response models as their synchronous counterparts.

## Registration

Both REST clients expose the three registration methods.
Registration requests use public endpoints and omit the client's Bearer key.

| Method | Input | Successful response |
| --- | --- | --- |
| `register_email(email)` | A reachable email address | Read the key from `response.data.api_key.key`. The key object can include limits and expiry. |
| `get_bot_challenge()` | Empty JSON object | Read `challenge_id`, `problem` and `expires_in` in seconds. Use `hint` and `answers_required` when present. |
| `register_bot(challenge_id, answer)` | The challenge ID and an answer string | Read `response.data.username`, `password`, `api_key` and optional expiry. |

The live challenge requested two answers separated by a comma and allowed 60 seconds to respond.
Read the instructions and expiry from each new challenge.
Keys and passwords use Pydantic `SecretStr` so printing a response or serializing it to JSON masks the credentials.
Call `.get_secret_value()` on the credential when configuring an authenticated client. [Registration reference](https://www.anysearch.com/docs/api-endpoints)

## MCP Tools

```python
from anysearch_py import Domain, MCPClient

with MCPClient(api_key="YOUR_ANYSEARCH_API_KEY") as client:
    tools = client.list_tools()
    markdown = client.get_sub_domains(domains=[Domain.FINANCE, Domain.HEALTH])

print([tool.name for tool in tools.tools])
print(markdown)
```

MCP discovery accepts up to five domains.
A nonempty `domains` list takes precedence over `domain`, and an empty list falls back to the single domain.
Each tool definition exposes its `input_schema`, optional `output_schema` and annotations.
Use a discovered name with `call_tool` and pass `next_cursor` to `list_tools(cursor=...)` if the server returns another page.

## MCP Search

```python
from anysearch_py import MCPClient

with MCPClient(api_key="YOUR_ANYSEARCH_API_KEY") as client:
    markdown = client.search("Python 3.15 new features", max_results=5)

print(markdown)
```

MCP advertises `max_results` as a JSON number from 1 to 10 with a default of 10.
The SDK preserves the number on the wire.
A live request with `1.5` returned one result.

## MCP Metadata and Feedback

Use `call_tool` to retain structured content and metadata alongside text.
`structured_content` exposes `structuredContent`, and `meta` exposes `_meta`.
Search metadata contains `request_id`.
Batch search accepts 1–5 queries and returns `request_ids` in input order.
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

Non-success HTTP responses raise `HTTPStatusError`, exposing `status`, `code`, `error_code`, `request_id`, `data`, and `headers`.
REST errors inside an HTTP 200 response raise `APIError` with the same business error fields.
An invalid email returned HTTP 200 with code `40001` and message `invalid_email`.
An expired or unknown challenge returned HTTP 410 with the request ID in `data.request_id`.
Registration responses can also supply the ID through `X-Request-ID`.
Treat request IDs as opaque strings because the recorded responses contain both hyphenated and compact IDs.
MCP errors raise `JSONRPCError`.
Invalid JSON and unexpected response schemas raise `ResponseDecodeError` and `ResponseValidationError`.

HTTP 402 messages can contain generated account credentials, so treat their messages as secrets and avoid logging them.
The SDK's default retry policy retries connection failures only.

## Catalog Changes

When upgrading from 0.3.1, update references to the removed `SearchTag` members.

| Domain | Removed tags | Newly advertised tags |
| --- | --- | --- |
| Agriculture | `agriculture.fao` | `agriculture.stats` |
| Resource | | `resource.video` |
| Security | `security.intel`, `security.noise`, `security.scan` | `security.asset`, `security.malware`, `security.threat_intel` |

Enum member names use uppercase, so `agriculture.stats` is `SearchTag.AGRICULTURE_STATS`.
Choose the security capability that matches the query and read its parameter definitions through `get_sub_domains`.
The live `agriculture.stats` definition required an `item`, and `resource.image` required a `type` of `asset` or `discover`.

## Tests

```bash
just check
uv run pytest --cov=anysearch_py --cov-report=term-missing
```

The default suite runs without credentials or internet access.
It uses `pytest-httpserver` to exercise real HTTP connections for all four clients, recorded service responses for schema checks, and Hypothesis for nested JSON serialization.
Both anonymous and authenticated request headers are checked locally.
The coverage gate requires at least 95% combined statement and branch coverage.

Run the public service tests explicitly:

```bash
uv run pytest tests/test_live.py --live=anonymous
uv run pytest tests/test_live.py --live=authenticated
uv run pytest tests/test_live.py --live=all
```

Each mode covers synchronous and asynchronous clients, REST and MCP methods, server validation, and invalid credentials.
The registration probe requests one public challenge per run and exercises the rejection paths for an invalid email and an invalid challenge ID.
Successful account creation is covered locally with example responses.
Authenticated tests read `ANYSEARCH_API_KEY` from the environment first, then the project `.env` through `python-dotenv`.
Requesting authenticated tests without a key is a configuration error.
Package code never reads `.env`.

Live tests consume service quota and submit score feedback for successful MCP searches.
They require public AnySearch and GitHub raw content access.
The public challenge endpoint can rate limit repeated runs and provide a retry delay in `Retry-After`.
Pytest failure reports redact the configured key and generated account credentials.
Captured responses and their provenance are documented in [tests/fixtures/README.md](tests/fixtures/README.md).
