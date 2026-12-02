"""HTTP clients for AnySearch."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import InitVar, dataclass, field
from importlib.metadata import version
from itertools import count
from typing import Any, ClassVar, Self

import urllib3
from urllib3.util import Retry, Timeout

from .exceptions import (
    HTTPStatusError,
    ResponseDecodeError,
    TransportError,
)
from .models import (
    APIErrorDetails,
    BatchSearchArguments,
    Domain,
    ExtractArguments,
    ExtractRequest,
    ExtractResponse,
    GetSubDomainsArguments,
    GetSubDomainsRequest,
    JsonObject,
    JSONRPCRequest,
    JSONRPCResponse,
    JsonValue,
    MCPArguments,
    MCPListToolsResult,
    MCPToolCall,
    MCPToolResponse,
    MCPToolResult,
    OutputFormat,
    ScoreArguments,
    ScoreFeedback,
    SearchArgumentInput,
    SearchArguments,
    SearchRequest,
    SearchResponse,
    SearchTag,
    SubDomainsResponse,
    ToolName,
    Zone,
)
from .registration import (
    BotChallengeResponse,
    BotRegistrationRequest,
    BotRegistrationResponse,
    EmailRegistrationRequest,
    EmailRegistrationResponse,
)

API_BASE_URL = "https://api.anysearch.com"
REST_SEARCH_PATH = "/v1/search"
REST_EXTRACT_PATH = "/v1/extract"
REST_SUB_DOMAINS_PATH = "/v1/sub-domains"
EMAIL_REGISTER_PATH = "/v1/auth/email/register"
BOT_CHALLENGE_PATH = "/v1/api/bot/challenge"
BOT_REGISTER_PATH = "/v1/api/bot/register"
_REGISTRATION_PATHS = {EMAIL_REGISTER_PATH, BOT_CHALLENGE_PATH, BOT_REGISTER_PATH}
MCP_PATH = "/mcp"
MCP_CLIENT = "mcp/1.0.0"
USER_AGENT = f"anysearch-py/{version('anysearch-py')}"

DEFAULT_TIMEOUT = Timeout(connect=10.0, read=30.0)
DEFAULT_RETRIES = Retry(
    total=2,
    connect=2,
    read=0,
    redirect=False,
    status=0,
    other=0,
    backoff_factor=0.25,
)
HTTP_OK_MIN = 200
HTTP_REDIRECT_MIN = 300


@dataclass(kw_only=True)
class _HTTPClient:
    api_key: str | None = field(default=None, repr=False)
    base_url: str = API_BASE_URL
    user_agent: str = USER_AGENT
    timeout: InitVar[Timeout] = DEFAULT_TIMEOUT
    retries: InitVar[Retry | bool | int] = DEFAULT_RETRIES
    http: Any = field(default=None, repr=False)
    owns_http: bool = field(init=False, repr=False)
    _pool_type: ClassVar[type[urllib3.PoolManager | urllib3.AsyncPoolManager]]
    _mcp_client: ClassVar[str | None] = None

    def __post_init__(self, timeout: Timeout, retries: Retry | bool | int) -> None:
        self.owns_http = self.http is None
        if self.owns_http:
            self.http = self._pool_type(timeout=timeout, retries=retries)

    def _headers(self, path: str) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": self.user_agent,
        }
        if self._mcp_client:
            headers["X-Anysearch-Client"] = self._mcp_client
        endpoint = "/" + path.partition("?")[0].strip("/")
        if self.api_key and endpoint not in _REGISTRATION_PATHS:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _url(self, path: str) -> str:
        return f"{self.base_url.rstrip('/')}/{path.lstrip('/')}"

    @staticmethod
    def _decode_response(response: Any, raw: bytes) -> Any:
        status = response.status
        success = HTTP_OK_MIN <= status < HTTP_REDIRECT_MIN
        try:
            payload = json.loads(raw.decode())
        except ValueError as exc:
            if success:
                msg = "response body is not valid JSON"
                raise ResponseDecodeError(msg, raw=raw) from exc
            payload = raw

        # The registration gateway can append its ID after the proxy's ID.
        header_ids = response.headers.get("X-Request-ID", "")
        request_id = header_ids.rpartition(",")[2].strip() or None
        if isinstance(payload, dict) and ("code" in payload or "jsonrpc" in payload):
            data = payload.get("data")
            nested_id = data.get("request_id") if isinstance(data, dict) else None
            if isinstance(nested_id, str) and nested_id:
                request_id = nested_id
            if request_id and not payload.get("request_id"):
                payload["request_id"] = request_id
        if success:
            return payload

        details = APIErrorDetails.from_payload(
            payload,
            fallback_message=f"HTTP {status} response from AnySearch",
        )
        raise HTTPStatusError(
            details.message,
            status=status,
            code=details.code,
            error_code=details.error_code,
            request_id=details.request_id or request_id,
            data=details.data,
            headers=dict(response.headers),
        )


class _SyncHTTPClient(_HTTPClient):
    _pool_type = urllib3.PoolManager

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        del exc_info
        self.close()

    def close(self) -> None:
        if self.owns_http:
            self.http.clear()

    def request_json(
        self,
        method: str,
        path: str,
        payload: JsonObject | None = None,
        *,
        fields: Sequence[tuple[str, str]] | None = None,
    ) -> Any:
        try:
            response = self.http.request(
                method,
                self._url(path),
                headers=self._headers(path),
                json=payload,
                fields=fields,
            )
            return self._decode_response(response, response.data)
        except urllib3.exceptions.HTTPError as exc:
            msg = "AnySearch HTTP request failed"
            raise TransportError(msg, cause=exc) from exc


class _AsyncHTTPClient(_HTTPClient):
    _pool_type = urllib3.AsyncPoolManager

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        del exc_info
        await self.aclose()

    async def aclose(self) -> None:
        if self.owns_http:
            await self.http.clear()

    async def request_json(
        self,
        method: str,
        path: str,
        payload: JsonObject | None = None,
        *,
        fields: Sequence[tuple[str, str]] | None = None,
    ) -> Any:
        try:
            response = await self.http.request(
                method,
                self._url(path),
                headers=self._headers(path),
                json=payload,
                fields=fields,
            )
            return self._decode_response(response, await response.data)
        except urllib3.exceptions.HTTPError as exc:
            msg = "AnySearch HTTP request failed"
            raise TransportError(msg, cause=exc) from exc


class Client(_SyncHTTPClient):
    """Synchronous AnySearch REST API client."""

    def search(
        self,
        query: SearchRequest | str,
        *,
        max_results: int | None = None,
        tag: SearchTag | str | None = None,
        zone: Zone | str | None = None,
        language: str | None = None,
        params: Mapping[str, JsonValue] | None = None,
        output_format: OutputFormat | str | None = None,
    ) -> SearchResponse:
        search_request = SearchRequest.from_input(
            query,
            max_results=max_results,
            tag=tag,
            zone=zone,
            language=language,
            params=params,
            output_format=output_format,
        )
        payload = self.request_json(
            "POST", REST_SEARCH_PATH, search_request.to_payload()
        )
        return SearchResponse.from_payload(payload)

    def extract(self, url: ExtractRequest | str) -> ExtractResponse:
        request = (
            url if isinstance(url, ExtractRequest) else ExtractRequest.from_url(url)
        )
        payload = self.request_json("POST", REST_EXTRACT_PATH, request.to_payload())
        return ExtractResponse.from_payload(payload)

    def get_sub_domains(
        self,
        *,
        domain: Domain | str | None = None,
        domains: Sequence[Domain | str] | None = None,
    ) -> SubDomainsResponse:
        request = GetSubDomainsRequest.from_selector(domain=domain, domains=domains)
        payload = self.request_json(
            "GET", REST_SUB_DOMAINS_PATH, fields=request.to_query_params()
        )
        return SubDomainsResponse.from_payload(payload)

    def register_email(self, email: str) -> EmailRegistrationResponse:
        request = EmailRegistrationRequest(email=email)
        payload = self.request_json("POST", EMAIL_REGISTER_PATH, request.to_payload())
        return EmailRegistrationResponse.from_payload(payload)

    def get_bot_challenge(self) -> BotChallengeResponse:
        payload = self.request_json("POST", BOT_CHALLENGE_PATH, {})
        return BotChallengeResponse.from_payload(payload)

    def register_bot(self, challenge_id: str, answer: str) -> BotRegistrationResponse:
        request = BotRegistrationRequest(challenge_id=challenge_id, answer=answer)
        payload = self.request_json("POST", BOT_REGISTER_PATH, request.to_payload())
        return BotRegistrationResponse.from_payload(payload)


@dataclass(kw_only=True)
class _MCPClient(_HTTPClient):
    _mcp_client = MCP_CLIENT
    ids: count[int] = field(default_factory=lambda: count(1), init=False, repr=False)

    def _list_request(self, cursor: str | None) -> JSONRPCRequest[JsonObject]:
        return JSONRPCRequest[JsonObject](
            id=next(self.ids),
            method="tools/list",
            params={} if cursor is None else {"cursor": cursor},
        )


class MCPClient(_MCPClient, _SyncHTTPClient):
    """Synchronous AnySearch MCP client."""

    def _rpc[ParamsT, DataT](
        self, request: JSONRPCRequest[ParamsT], response: type[JSONRPCResponse[DataT]]
    ) -> DataT:
        payload = self.request_json("POST", MCP_PATH, request.to_payload())
        return response.from_payload(payload, expected_id=request.id)

    def list_tools(self, *, cursor: str | None = None) -> MCPListToolsResult:
        return self._rpc(
            self._list_request(cursor), JSONRPCResponse[MCPListToolsResult]
        )

    def call_tool(
        self,
        tool: ToolName | str | MCPArguments | MCPToolCall,
        arguments: Mapping[str, JsonValue] | None = None,
    ) -> MCPToolResult:
        tool_call = MCPToolCall.from_arguments(tool, arguments)
        return self._rpc(tool_call.to_request(next(self.ids)), MCPToolResponse)

    def search(
        self,
        query: SearchArguments | str | Mapping[str, Any],
        *,
        domain: Domain | str | None = None,
        sub_domain: str | None = None,
        sub_domain_params: Mapping[str, JsonValue] | None = None,
        max_results: float | None = None,
    ) -> str:
        args = SearchArguments.from_input(
            query,
            domain=domain,
            sub_domain=sub_domain,
            sub_domain_params=sub_domain_params,
            max_results=max_results,
        )
        return self.call_tool(args).text

    def batch_search(
        self,
        queries: Sequence[SearchArgumentInput] | BatchSearchArguments,
        *,
        domain: Domain | str | None = None,
        sub_domain: str | None = None,
        sub_domain_params: Mapping[str, JsonValue] | None = None,
    ) -> str:
        args = BatchSearchArguments.from_queries(
            queries,
            domain=domain,
            sub_domain=sub_domain,
            sub_domain_params=sub_domain_params,
        )
        return self.call_tool(args).text

    def get_sub_domains(
        self,
        *,
        domain: Domain | str | None = None,
        domains: Sequence[Domain | str] | None = None,
    ) -> str:
        args = GetSubDomainsArguments.from_selector(domain=domain, domains=domains)
        return self.call_tool(args).text

    def extract(self, url: str) -> str:
        return self.call_tool(ExtractArguments.from_url(url)).text

    def score(
        self,
        feedbacks: ScoreArguments | Sequence[ScoreFeedback | Mapping[str, Any]],
    ) -> str:
        return self.call_tool(ScoreArguments.from_feedbacks(feedbacks)).text


class AsyncClient(_AsyncHTTPClient):
    """Asynchronous AnySearch REST API client."""

    async def search(
        self,
        query: SearchRequest | str,
        *,
        max_results: int | None = None,
        tag: SearchTag | str | None = None,
        zone: Zone | str | None = None,
        language: str | None = None,
        params: Mapping[str, JsonValue] | None = None,
        output_format: OutputFormat | str | None = None,
    ) -> SearchResponse:
        search_request = SearchRequest.from_input(
            query,
            max_results=max_results,
            tag=tag,
            zone=zone,
            language=language,
            params=params,
            output_format=output_format,
        )
        payload = await self.request_json(
            "POST", REST_SEARCH_PATH, search_request.to_payload()
        )
        return SearchResponse.from_payload(payload)

    async def extract(self, url: ExtractRequest | str) -> ExtractResponse:
        request = (
            url if isinstance(url, ExtractRequest) else ExtractRequest.from_url(url)
        )
        payload = await self.request_json(
            "POST", REST_EXTRACT_PATH, request.to_payload()
        )
        return ExtractResponse.from_payload(payload)

    async def get_sub_domains(
        self,
        *,
        domain: Domain | str | None = None,
        domains: Sequence[Domain | str] | None = None,
    ) -> SubDomainsResponse:
        request = GetSubDomainsRequest.from_selector(domain=domain, domains=domains)
        payload = await self.request_json(
            "GET", REST_SUB_DOMAINS_PATH, fields=request.to_query_params()
        )
        return SubDomainsResponse.from_payload(payload)

    async def register_email(self, email: str) -> EmailRegistrationResponse:
        request = EmailRegistrationRequest(email=email)
        payload = await self.request_json(
            "POST", EMAIL_REGISTER_PATH, request.to_payload()
        )
        return EmailRegistrationResponse.from_payload(payload)

    async def get_bot_challenge(self) -> BotChallengeResponse:
        payload = await self.request_json("POST", BOT_CHALLENGE_PATH, {})
        return BotChallengeResponse.from_payload(payload)

    async def register_bot(
        self, challenge_id: str, answer: str
    ) -> BotRegistrationResponse:
        request = BotRegistrationRequest(challenge_id=challenge_id, answer=answer)
        payload = await self.request_json(
            "POST", BOT_REGISTER_PATH, request.to_payload()
        )
        return BotRegistrationResponse.from_payload(payload)


class AsyncMCPClient(_MCPClient, _AsyncHTTPClient):
    """Asynchronous AnySearch MCP client."""

    async def _rpc[ParamsT, DataT](
        self, request: JSONRPCRequest[ParamsT], response: type[JSONRPCResponse[DataT]]
    ) -> DataT:
        payload = await self.request_json("POST", MCP_PATH, request.to_payload())
        return response.from_payload(payload, expected_id=request.id)

    async def list_tools(self, *, cursor: str | None = None) -> MCPListToolsResult:
        return await self._rpc(
            self._list_request(cursor), JSONRPCResponse[MCPListToolsResult]
        )

    async def call_tool(
        self,
        tool: ToolName | str | MCPArguments | MCPToolCall,
        arguments: Mapping[str, JsonValue] | None = None,
    ) -> MCPToolResult:
        tool_call = MCPToolCall.from_arguments(tool, arguments)
        return await self._rpc(tool_call.to_request(next(self.ids)), MCPToolResponse)

    async def search(
        self,
        query: SearchArguments | str | Mapping[str, Any],
        *,
        domain: Domain | str | None = None,
        sub_domain: str | None = None,
        sub_domain_params: Mapping[str, JsonValue] | None = None,
        max_results: float | None = None,
    ) -> str:
        args = SearchArguments.from_input(
            query,
            domain=domain,
            sub_domain=sub_domain,
            sub_domain_params=sub_domain_params,
            max_results=max_results,
        )
        result = await self.call_tool(args)
        return result.text

    async def batch_search(
        self,
        queries: Sequence[SearchArgumentInput] | BatchSearchArguments,
        *,
        domain: Domain | str | None = None,
        sub_domain: str | None = None,
        sub_domain_params: Mapping[str, JsonValue] | None = None,
    ) -> str:
        args = BatchSearchArguments.from_queries(
            queries,
            domain=domain,
            sub_domain=sub_domain,
            sub_domain_params=sub_domain_params,
        )
        result = await self.call_tool(args)
        return result.text

    async def get_sub_domains(
        self,
        *,
        domain: Domain | str | None = None,
        domains: Sequence[Domain | str] | None = None,
    ) -> str:
        args = GetSubDomainsArguments.from_selector(domain=domain, domains=domains)
        result = await self.call_tool(args)
        return result.text

    async def extract(self, url: str) -> str:
        result = await self.call_tool(ExtractArguments.from_url(url))
        return result.text

    async def score(
        self,
        feedbacks: ScoreArguments | Sequence[ScoreFeedback | Mapping[str, Any]],
    ) -> str:
        result = await self.call_tool(ScoreArguments.from_feedbacks(feedbacks))
        return result.text
