from __future__ import annotations

import re
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from anysearch_py import (
    AsyncClient,
    AsyncMCPClient,
    BatchSearchArguments,
    Client,
    Domain,
    ExtractArguments,
    GetSubDomainsArguments,
    HTTPStatusError,
    JSONRPCError,
    MCPClient,
    ScoreArguments,
    ScoreFeedback,
    SearchArguments,
    SearchTag,
    ToolName,
)
from tests.support import EXTRACT_URL, assert_mcp_domains, opened_client, resolve

pytestmark = pytest.mark.live
QUERY = "pytest official documentation"


def documentation_feedback(text: str, site: str) -> ScoreFeedback:
    request_id = re.search(r"(?m)^request_id: (\S+)$", text)
    assert request_id
    score = 5 if site in text else 3 if "**URL**" in text else 1
    return ScoreFeedback(request_id=request_id[1], score=score)


@pytest.mark.parametrize("output_format", ["json", "markdown"])
async def test_rest_search(
    live_rest_client: Client | AsyncClient, output_format: str
) -> None:
    response = await resolve(
        live_rest_client.search(QUERY, max_results=1, output_format=output_format)
    )
    assert response.ok
    assert response.request_id
    assert len(response.data.results) == 1
    assert response.data.metadata.total_results == 1
    assert response.data.metadata.search_time_ms >= 0
    assert response.data.results[0].url.host
    if output_format == "markdown":
        assert response.data.results[0].content
        assert response.data.results[0].content.startswith("## ")


async def test_rest_domain_discovery(live_rest_client: Client | AsyncClient) -> None:
    directory = await resolve(live_rest_client.get_domains())
    assert directory.request_id
    counts = {item.domain: item.sub_domain_count for item in directory.data.domains}
    assert counts.keys() == set(Domain)
    response = await resolve(
        live_rest_client.get_sub_domains(domains=[*counts, Domain.CODE])
    )
    assert response.ok
    assert response.request_id
    assert {
        item.domain: len(item.sub_domains) for item in response.data.domains
    } == counts
    assert len(response.data.domains) == len(Domain)
    assert {
        item.sub_domain
        for domain in response.data.domains
        for item in domain.sub_domains
    } == set(SearchTag)
    code = next(item for item in response.data.domains if item.domain == "code")
    capabilities = {item.sub_domain: item for item in code.sub_domains}
    assert not capabilities[SearchTag.CODE_DOC].params["library"].required
    assert {"precision", "read_id"} <= capabilities[SearchTag.CODE_QA].params.keys()


async def test_rest_vertical_search(live_rest_client: Client | AsyncClient) -> None:
    response = await resolve(
        live_rest_client.search(
            "World wheat production in 2023",
            tag=SearchTag.AGRICULTURE_STATS,
            params={
                "item": "Wheat",
                "element": "Production",
                "area": "World",
                "year": "2023",
            },
            max_results=1,
        )
    )
    assert response.request_id
    assert len(response.data.results) == response.data.metadata.total_results == 1


async def test_rest_extract(live_rest_client: Client | AsyncClient) -> None:
    response = await resolve(live_rest_client.extract(EXTRACT_URL))
    assert response.ok
    assert response.request_id
    assert str(response.data.url) == EXTRACT_URL
    assert "# anysearch-py" in response.data.content


@pytest.mark.parametrize(
    ("method", "path", "payload", "error_code"),
    [
        ("POST", "/v1/search", {}, None),
        ("POST", "/v1/extract", {"url": "ftp://example.com"}, "invalid_extract_url"),
        ("GET", "/v1/sub-domains", None, None),
        ("GET", "/v1/sub-domains?domain=unknown", None, None),
    ],
)
async def test_rest_server_validation(
    live_rest_client: Client | AsyncClient,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
    error_code: str | None,
) -> None:
    with pytest.raises(HTTPStatusError) as caught:
        await resolve(live_rest_client.request_json(method, path, payload))
    assert caught.value.status == 400
    assert caught.value.code == -1
    assert caught.value.error_code == error_code
    assert caught.value.request_id


async def test_mcp_discovery_and_schemas(
    live_mcp_client: MCPClient | AsyncMCPClient,
) -> None:
    result = await resolve(live_mcp_client.list_tools())
    tools = {tool.name: tool for tool in result.tools}
    assert set(ToolName) <= tools.keys()
    assert_mcp_domains(
        tools["search"].input_schema, tools["get_sub_domains"].input_schema
    )
    for arguments in (
        GetSubDomainsArguments(domain=Domain.CYBERSECURITY),
        SearchArguments(
            query=QUERY, domain=Domain.GENERAL, sub_domain=SearchTag.GENERAL_REALTIME
        ),
        BatchSearchArguments.from_queries([QUERY]),
        ExtractArguments.from_url(EXTRACT_URL),
        ScoreArguments(feedbacks=(ScoreFeedback(request_id="schema-check", score=1),)),
    ):
        Draft202012Validator(tools[arguments.tool_name].input_schema).validate(
            arguments.to_payload()
        )
    text = await resolve(
        live_mcp_client.get_sub_domains(
            domain=Domain.GAMING, domains=[Domain.CODE, Domain.RESOURCE]
        )
    )
    assert "code.doc" in text
    assert "code.qa" in text
    assert "resource.video" in text
    assert "gaming.store" not in text


async def test_mcp_search(live_mcp_client: MCPClient | AsyncMCPClient) -> None:
    text = await resolve(
        live_mcp_client.search(
            "Latest Python release this week",
            domain=Domain.GENERAL,
            sub_domain=SearchTag.GENERAL_REALTIME,
            max_results=1.5,
        )
    )
    feedback = documentation_feedback(text, "python.org")
    assert await resolve(live_mcp_client.score([feedback])) == "success"


async def test_mcp_search_metadata_and_score(
    live_mcp_client: MCPClient | AsyncMCPClient,
) -> None:
    result = await resolve(
        live_mcp_client.call_tool(SearchArguments(query=QUERY, max_results=1))
    )
    assert result.text
    assert result.meta
    feedback = documentation_feedback(result.text, "docs.pytest.org")
    assert result.meta["request_id"] == feedback.request_id
    assert await resolve(live_mcp_client.score([feedback])) == "success"


async def test_mcp_batch_search(live_mcp_client: MCPClient | AsyncMCPClient) -> None:
    text = await resolve(
        live_mcp_client.batch_search([
            {"query": QUERY, "max_results": 1},
            {
                "query": "Hypothesis official Python testing documentation",
                "max_results": 1,
            },
        ])
    )
    assert "## Query 1:" in text
    assert "## Query 2:" in text
    first, second = text.split("## Query ")[1:]
    feedbacks = [
        documentation_feedback(first, "docs.pytest.org"),
        documentation_feedback(second, "hypothesis.readthedocs.io"),
    ]
    assert await resolve(live_mcp_client.score(feedbacks)) == "success"


async def test_mcp_extract(live_mcp_client: MCPClient | AsyncMCPClient) -> None:
    result = await resolve(
        live_mcp_client.call_tool(ExtractArguments.from_url(EXTRACT_URL))
    )
    assert "# anysearch-py" in result.text
    assert result.structured_content
    assert result.structured_content["url"] == EXTRACT_URL
    content = result.structured_content["content"]
    assert isinstance(content, str)
    assert "# anysearch-py" in content
    assert result.meta
    assert result.meta["request_id"]


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("search", {}, "query"),
        ("extract", {"url": "ftp://example.com"}, "url"),
        ("get_sub_domains", {}, "domain"),
        ("get_sub_domains", {"domain": "general"}, "vertical"),
        ("batch_search", {"queries": []}, "queries"),
        ("batch_search", {"queries": [{"query": QUERY}, {}]}, "query"),
        ("score", {"feedbacks": []}, "feedbacks"),
    ],
)
async def test_mcp_server_validation(
    live_mcp_client: MCPClient | AsyncMCPClient,
    tool: str,
    arguments: dict[str, Any],
    message: str,
) -> None:
    with pytest.raises(JSONRPCError) as caught:
        await resolve(live_mcp_client.call_tool(tool, arguments))
    assert message in str(caught.value).lower()
    assert caught.value.request_id


@pytest.mark.parametrize("client_type", [Client, AsyncClient])
@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("POST", "/v1/search", {"query": QUERY, "max_results": 1}),
        ("POST", "/v1/extract", {"url": EXTRACT_URL}),
        ("GET", "/v1/domains", None),
        ("GET", "/v1/sub-domains?domain=code", None),
    ],
)
async def test_rest_invalid_key(
    client_type: type[Client | AsyncClient],
    method: str,
    path: str,
    payload: dict[str, Any] | None,
) -> None:
    async with opened_client(
        client_type(api_key="invalid-sdk-contract-test-key")
    ) as client:
        with pytest.raises(HTTPStatusError) as caught:
            await resolve(client.request_json(method, path, payload))
    assert caught.value.status == 401
    assert caught.value.error_code == "invalid_api_key"
    assert caught.value.request_id


@pytest.mark.parametrize("client_type", [MCPClient, AsyncMCPClient])
@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("search", {"query": QUERY}),
        ("extract", {"url": EXTRACT_URL}),
        ("get_sub_domains", {"domain": "code"}),
    ],
)
async def test_mcp_invalid_key(
    client_type: type[MCPClient | AsyncMCPClient], tool: str, arguments: dict[str, Any]
) -> None:
    async with opened_client(
        client_type(api_key="invalid-sdk-contract-test-key")
    ) as client:
        with pytest.raises(JSONRPCError, match="invalid_api_key") as caught:
            await resolve(client.call_tool(tool, arguments))
    assert caught.value.request_id
