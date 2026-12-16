"""Pydantic models shared by the AnySearch REST and MCP clients."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Annotated, Any, ClassVar, Literal, Self

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    computed_field,
    model_validator,
)

from .exceptions import APIError, JSONRPCError, ResponseValidationError

type JsonScalar = StrictStr | StrictInt | StrictFloat | StrictBool | None
type JsonValue = JsonScalar | list[JsonValue] | dict[str, JsonValue]
type JsonObject = dict[str, JsonValue]
type SearchArgumentInput = SearchArguments | str | Mapping[str, Any]

NonEmptyString = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
SubDomainName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=3,
        pattern=r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$",
    ),
]

_JSON_VALUE = TypeAdapter(JsonValue)
_EXTRACT_BODY_LIMIT = 16 * 1024


def _provided(**options: object) -> dict[str, object]:
    return {key: value for key, value in options.items() if value is not None}


def _is_non_string_sequence(value: object) -> bool:
    return isinstance(value, Sequence) and not isinstance(
        value, str | bytes | bytearray
    )


class StrictRequestModel(BaseModel):
    """Base class for outbound payloads."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        validate_by_name=True,
        validate_default=True,
        allow_inf_nan=False,
    )

    def to_payload(self) -> JsonObject:
        dumped = self.model_dump(mode="json", by_alias=True, exclude_none=True)
        if not isinstance(dumped, dict):
            msg = "model dump did not produce a JSON object"
            raise TypeError(msg)
        return dumped


class ResponseModel(BaseModel):
    """Base class for inbound payloads."""

    model_config = ConfigDict(
        extra="allow",
        frozen=True,
        validate_by_name=True,
        validate_default=True,
    )


class Domain(StrEnum):
    ACADEMIC = "academic"
    AGRICULTURE = "agriculture"
    BUSINESS = "business"
    CODE = "code"
    CYBERSECURITY = "cybersecurity"
    ENERGY = "energy"
    ENVIRONMENT = "environment"
    FILM = "film"
    FINANCE = "finance"
    GAMING = "gaming"
    GENERAL = "general"
    HEALTH = "health"
    IP = "ip"
    LEGAL = "legal"
    RESOURCE = "resource"
    SOCIAL_MEDIA = "social_media"
    TRAVEL = "travel"


class SearchTag(StrEnum):
    ACADEMIC_CITATION = "academic.citation"
    ACADEMIC_PAPER = "academic.paper"
    AGRICULTURE_STATS = "agriculture.stats"
    BUSINESS_COMPANY = "business.company"
    BUSINESS_JOBS = "business.jobs"
    BUSINESS_PEOPLE = "business.people"
    CODE_DOC = "code.doc"
    CODE_QA = "code.qa"
    CODE_SNIPPET = "code.snippet"
    CYBERSECURITY_ASSET = "cybersecurity.asset"
    CYBERSECURITY_MALWARE = "cybersecurity.malware"
    CYBERSECURITY_THREAT_INTEL = "cybersecurity.threat_intel"
    CYBERSECURITY_VULN = "cybersecurity.vuln"
    ENERGY_ELECTRICITY = "energy.electricity"
    ENERGY_PRODUCTION = "energy.production"
    ENVIRONMENT_AQI = "environment.aqi"
    FILM_INFO = "film.info"
    FINANCE_CALENDAR = "finance.calendar"
    FINANCE_FUNDAMENTAL = "finance.fundamental"
    FINANCE_MACRO = "finance.macro"
    FINANCE_NEWS = "finance.news"
    FINANCE_QUOTE = "finance.quote"
    FINANCE_SCREEN = "finance.screen"
    GAMING_ESPORTS = "gaming.esports"
    GAMING_STORE = "gaming.store"
    GENERAL_GENERAL = "general.general"
    GENERAL_REALTIME = "general.realtime"
    HEALTH_DRUG = "health.drug"
    HEALTH_STATS = "health.stats"
    HEALTH_TRIAL = "health.trial"
    IP_PATENT = "ip.patent"
    LEGAL_ENFORCEMENT = "legal.enforcement"
    LEGAL_JUDICIAL = "legal.judicial"
    LEGAL_LEGISLATION = "legal.legislation"
    RESOURCE_IMAGE = "resource.image"
    RESOURCE_VIDEO = "resource.video"
    SOCIAL_MEDIA_SOCIAL_MEDIA = "social_media.social_media"
    TRAVEL_FLIGHT = "travel.flight"
    TRAVEL_FLIGHT_STATUS = "travel.flight_status"


class Zone(StrEnum):
    CHINA = "cn"
    INTERNATIONAL = "intl"


class OutputFormat(StrEnum):
    JSON = "json"
    MARKDOWN = "markdown"


class ToolName(StrEnum):
    SEARCH = "search"
    BATCH_SEARCH = "batch_search"
    GET_SUB_DOMAINS = "get_sub_domains"
    EXTRACT = "extract"
    SCORE = "score"


class SearchRequest(StrictRequestModel):
    """REST /v1/search request."""

    query: NonEmptyString
    max_results: StrictInt = Field(default=10, ge=1, le=10)
    tag: SearchTag | SubDomainName | None = None
    zone: Zone | None = None
    language: NonEmptyString | None = None
    params: JsonObject | None = None
    format: OutputFormat = OutputFormat.JSON

    @classmethod
    def from_input(
        cls,
        query: SearchRequest | str,
        *,
        max_results: int | None = None,
        tag: SearchTag | str | None = None,
        zone: Zone | str | None = None,
        language: str | None = None,
        params: Mapping[str, JsonValue] | None = None,
        output_format: OutputFormat | str | None = None,
    ) -> SearchRequest:
        modifiers = _provided(
            max_results=max_results,
            tag=tag,
            zone=zone,
            language=language,
            params=params,
            format=output_format,
        )
        if isinstance(query, SearchRequest):
            if modifiers:
                msg = "keyword arguments cannot be combined with SearchRequest"
                raise ValueError(msg)
            return query
        return cls.model_validate({"query": query, **modifiers})


class SearchResult(ResponseModel):
    """One REST search result."""

    title: str
    url: AnyHttpUrl
    snippet: str | None = None
    content: str | None = None
    published_at: str | None = None
    metadata: JsonValue = None


class SearchMetadata(ResponseModel):
    """REST search metadata."""

    total_results: StrictInt = Field(ge=0)
    search_time_ms: StrictInt = Field(ge=0)


class SearchData(ResponseModel):
    """REST search data envelope."""

    results: tuple[SearchResult, ...]
    metadata: SearchMetadata


class APIErrorDetails(ResponseModel):
    """Normalized application error details."""

    message: str
    code: int | str | None = None
    error_code: str | None = None
    request_id: str | None = None
    data: JsonValue | None = None

    @classmethod
    def from_payload(cls, payload: Any, *, fallback_message: str) -> Self:
        if not isinstance(payload, dict):
            return cls(
                message=fallback_message,
                data=cls.coerce_json(payload),
            )

        code = payload.get("code")
        if not isinstance(code, int | str):
            code = payload.get("symbol")
        if not isinstance(code, int | str):
            code = None

        message = payload.get("message")
        if not isinstance(message, str) or not message.strip():
            message = payload.get("error")
        if not isinstance(message, str) or not message.strip():
            message = fallback_message

        request_id = payload.get("request_id")
        if not isinstance(request_id, str):
            request_id = None

        return cls(
            message=message,
            code=code,
            error_code=(
                payload.get("error_code")
                if isinstance(payload.get("error_code"), str)
                else None
            ),
            request_id=request_id,
            data=cls.coerce_json(payload.get("data")),
        )

    @staticmethod
    def coerce_json(value: Any) -> JsonValue:
        try:
            return _JSON_VALUE.validate_python(value)
        except ValidationError:
            if isinstance(value, bytes):
                try:
                    return value.decode()
                except UnicodeDecodeError:
                    pass
            return str(value)


class APIEnvelope[DataT](ResponseModel):
    """Standard REST response envelope."""

    code: StrictInt
    message: str
    request_id: str | None = None
    error_code: str | None = None
    data: DataT | None = None

    @computed_field
    @property
    def ok(self) -> bool:
        return self.code == 0

    def raise_if_error(self) -> None:
        if self.ok:
            return

        raise APIError(
            self.message or "AnySearch request failed",
            code=self.code,
            error_code=self.error_code,
            request_id=self.request_id,
            data=APIErrorDetails.coerce_json(self.data),
        )

    @classmethod
    def from_payload(cls, payload: Any) -> Self:
        try:
            # Error data can have a different shape from the endpoint's success data.
            if not isinstance(payload, dict) or payload.get("code") != 0:
                APIEnvelope[Any].model_validate(payload).raise_if_error()
            return cls.model_validate(payload)
        except ValidationError as exc:
            msg = f"response does not match the {cls.__name__} schema"
            raise ResponseValidationError(msg, payload=payload) from exc


class SearchResponse(APIEnvelope[SearchData]):
    """Successful REST search response."""

    data: SearchData


class _ExtractURL(StrictRequestModel):
    url: AnyHttpUrl

    @classmethod
    def from_url(cls, url: Self | str) -> Self:
        if isinstance(url, cls):
            return url
        return cls.model_validate({"url": url})


class ExtractRequest(_ExtractURL):
    """REST /v1/extract request."""

    @model_validator(mode="after")
    def validate_body_size(self) -> Self:
        if len(self.model_dump_json().encode()) > _EXTRACT_BODY_LIMIT:
            msg = "extract request body exceeds 16 KiB"
            raise ValueError(msg)
        return self


class ExtractData(ResponseModel):
    url: AnyHttpUrl
    title: str
    content: str


class ExtractResponse(APIEnvelope[ExtractData]):
    data: ExtractData


class DomainSummary(ResponseModel):
    domain: str
    description: str
    sub_domain_count: StrictInt = Field(ge=0)


class _DiscoveryData(ResponseModel):
    billing_contract_version: StrictInt | None = None
    topology_generation: str | None = None
    topology_version: StrictInt | None = None


class DomainsData(_DiscoveryData):
    domains: tuple[DomainSummary, ...]


class DomainsResponse(APIEnvelope[DomainsData]):
    data: DomainsData


class _DomainSelector(StrictRequestModel):
    domain: NonEmptyString | None = None
    domains: tuple[NonEmptyString, ...] | None = Field(default=None, min_length=1)

    @classmethod
    def from_selector(
        cls,
        *,
        domain: Domain | str | None = None,
        domains: Sequence[Domain | str] | None = None,
    ) -> Self:
        if domains is not None and not _is_non_string_sequence(domains):
            msg = "domains must be a sequence of domain names"
            raise TypeError(msg)
        return cls.model_validate({"domain": domain, "domains": domains})

    @model_validator(mode="after")
    def validate_domain_selector(self) -> Self:
        if (self.domain is None) == (self.domains is None):
            msg = "provide exactly one of domain or domains"
            raise ValueError(msg)
        return self


class GetSubDomainsRequest(_DomainSelector):
    """REST /v1/sub-domains selectors."""

    def to_query_params(self) -> list[tuple[str, str]]:
        domains = (self.domain,) if self.domain is not None else self.domains or ()
        return [("domain", domain) for domain in domains]


class SubDomainParameter(ResponseModel):
    description: str
    required: StrictBool
    sort_order: StrictInt | None = None


class SubDomain(ResponseModel):
    sub_domain: str
    description: str
    params: dict[str, SubDomainParameter] = Field(default_factory=dict)


class DomainCapabilities(ResponseModel):
    domain: str
    description: str
    sub_domains: tuple[SubDomain, ...]


class SubDomainsData(_DiscoveryData):
    domains: tuple[DomainCapabilities, ...]


class SubDomainsResponse(APIEnvelope[SubDomainsData]):
    data: SubDomainsData


class MCPArguments(StrictRequestModel):
    """Base class for MCP tool arguments."""

    tool_name: ClassVar[ToolName]

    def to_tool_call(self) -> MCPToolCall:
        return MCPToolCall(name=self.tool_name, arguments=self.to_payload())


class SearchArguments(MCPArguments):
    """MCP search tool arguments."""

    tool_name = ToolName.SEARCH

    query: NonEmptyString
    domain: Domain | None = None
    sub_domain: SubDomainName | None = None
    sub_domain_params: JsonObject | None = None
    max_results: StrictInt | StrictFloat | None = Field(default=None, ge=1, le=10)

    @classmethod
    def from_input(
        cls,
        arguments: SearchArgumentInput,
        *,
        domain: Domain | str | None = None,
        sub_domain: str | None = None,
        sub_domain_params: Mapping[str, JsonValue] | None = None,
        max_results: float | None = None,
    ) -> SearchArguments:
        modifiers = _provided(
            domain=domain,
            sub_domain=sub_domain,
            sub_domain_params=sub_domain_params,
            max_results=max_results,
        )
        if isinstance(arguments, SearchArguments):
            if modifiers:
                msg = "keyword arguments cannot be combined with SearchArguments"
                raise ValueError(msg)
            return arguments
        if isinstance(arguments, str):
            return cls.model_validate({"query": arguments, **modifiers})
        return cls.model_validate({**arguments, **modifiers})

    @model_validator(mode="after")
    def validate_vertical_shape(self) -> Self:
        if self.domain is None:
            if self.sub_domain is not None or self.sub_domain_params is not None:
                msg = "sub_domain and sub_domain_params require domain"
                raise ValueError(msg)
            return self
        if self.sub_domain is None:
            msg = "sub_domain is required when domain is provided"
            raise ValueError(msg)
        return self


class BatchSearchArguments(MCPArguments):
    """MCP batch_search tool arguments."""

    tool_name = ToolName.BATCH_SEARCH

    queries: tuple[SearchArguments, ...] = Field(min_length=1, max_length=5)

    @classmethod
    def from_queries(
        cls,
        queries: BatchSearchArguments | Sequence[SearchArgumentInput],
        *,
        domain: Domain | str | None = None,
        sub_domain: str | None = None,
        sub_domain_params: Mapping[str, JsonValue] | None = None,
    ) -> BatchSearchArguments:
        shared = _provided(
            domain=domain, sub_domain=sub_domain, sub_domain_params=sub_domain_params
        )
        if isinstance(queries, BatchSearchArguments):
            if shared:
                msg = "shared arguments cannot be combined with BatchSearchArguments"
                raise ValueError(msg)
            return queries
        if not _is_non_string_sequence(queries):
            msg = "queries must be a sequence of search inputs"
            raise TypeError(msg)

        items = []
        for query in queries:
            item = query
            if isinstance(query, str):
                item = {"query": query, **shared}
            elif isinstance(query, SearchArguments | Mapping):
                item = dict(query)
                for key, value in shared.items():
                    if item.get(key) is None:
                        item[key] = value
            items.append(item)
        return cls.model_validate({"queries": items})


class GetSubDomainsArguments(_DomainSelector, MCPArguments):
    """MCP get_sub_domains tool arguments."""

    tool_name = ToolName.GET_SUB_DOMAINS

    domain: Domain | None = None
    domains: tuple[Domain, ...] | None = Field(default=None, min_length=1, max_length=5)

    @model_validator(mode="before")
    @classmethod
    def select_domains(cls, value: Any) -> Any:
        if isinstance(value, Mapping) and _is_non_string_sequence(value.get("domains")):
            ignored = "domain" if value["domains"] else "domains"
            return {**value, ignored: None}
        return value

    @model_validator(mode="after")
    def validate_vertical_domains(self) -> Self:
        if self.domain is Domain.GENERAL or Domain.GENERAL in (self.domains or ()):
            msg = "get_sub_domains only accepts vertical domains, omit general"
            raise ValueError(msg)
        return self


class ExtractArguments(_ExtractURL, MCPArguments):
    """MCP extract tool arguments."""

    tool_name = ToolName.EXTRACT


class ScoreFeedback(StrictRequestModel):
    request_id: NonEmptyString = Field(max_length=64)
    score: StrictInt = Field(ge=1, le=5)


class ScoreArguments(MCPArguments):
    """MCP score tool arguments."""

    tool_name = ToolName.SCORE

    feedbacks: tuple[ScoreFeedback, ...] = Field(min_length=1, max_length=10)

    @classmethod
    def from_feedbacks(
        cls,
        feedbacks: ScoreArguments | Sequence[ScoreFeedback | Mapping[str, Any]],
    ) -> Self:
        if isinstance(feedbacks, cls):
            return feedbacks
        return cls.model_validate({"feedbacks": feedbacks})


class MCPContentBlock(ResponseModel):
    """One MCP content block."""

    type: str
    text: str | None = None

    @model_validator(mode="after")
    def validate_text_block(self) -> Self:
        if self.type == "text" and self.text is None:
            msg = "MCP text content must include text"
            raise ValueError(msg)
        return self


class MCPTool(ResponseModel):
    """A tool advertised by the remote AnySearch server."""

    name: str
    description: str | None = None
    input_schema: JsonObject = Field(alias="inputSchema")
    output_schema: JsonObject | None = Field(default=None, alias="outputSchema")
    annotations: JsonObject | None = None


class MCPListToolsResult(ResponseModel):
    tools: tuple[MCPTool, ...]
    next_cursor: str | None = Field(default=None, alias="nextCursor")


class MCPToolResult(ResponseModel):
    """MCP tools/call result."""

    content: tuple[MCPContentBlock, ...]
    is_error: StrictBool = Field(default=False, alias="isError")
    structured_content: JsonObject | None = Field(
        default=None, alias="structuredContent"
    )
    meta: JsonObject | None = Field(default=None, alias="_meta")

    @computed_field
    @property
    def text(self) -> str:
        return "\n".join(
            block.text for block in self.content if block.type == "text" and block.text
        )

    def raise_if_error(self, *, request_id: str | None = None) -> None:
        if not self.is_error:
            return

        metadata_id = (self.meta or {}).get("request_id")
        raise JSONRPCError(
            self.text or "MCP tool returned an error",
            request_id=(
                metadata_id
                if isinstance(metadata_id, str) and metadata_id
                else request_id
            ),
        )


class JSONRPCErrorObject(ResponseModel):
    code: StrictInt
    message: str
    data: JsonValue | None = None

    def raise_error(self, *, request_id: str | None = None) -> None:
        raise JSONRPCError(
            self.message, code=self.code, data=self.data, request_id=request_id
        )


class JSONRPCResponse[DataT](ResponseModel):
    jsonrpc: Literal["2.0"]
    id: StrictInt | StrictStr
    request_id: str | None = None
    result: DataT | None = None
    error: JSONRPCErrorObject | None = None

    @model_validator(mode="after")
    def validate_result_or_error(self) -> Self:
        if ("result" in self.model_fields_set) == ("error" in self.model_fields_set):
            msg = "JSON-RPC response must contain exactly one of result or error"
            raise ValueError(msg)
        return self

    def unwrap(self) -> DataT:
        if self.error is not None:
            self.error.raise_error(request_id=self.request_id)
        if self.result is None:
            msg = "MCP response is missing result"
            raise ResponseValidationError(msg, payload=self.model_dump(mode="json"))
        return self.result

    @classmethod
    def from_payload(
        cls,
        payload: Any,
        *,
        expected_id: int | str | None = None,
    ) -> DataT:
        try:
            response = cls.model_validate(payload)
        except ValidationError as exc:
            msg = "MCP response does not match the JSON-RPC schema"
            raise ResponseValidationError(msg, payload=payload) from exc
        if expected_id is not None and response.id != expected_id:
            msg = "MCP response id does not match request id"
            raise ResponseValidationError(msg, payload=payload)
        return response.unwrap()


class MCPToolResponse(JSONRPCResponse[MCPToolResult]):
    """Successful MCP tools/call response."""

    def unwrap(self) -> MCPToolResult:
        result = super().unwrap()
        result.raise_if_error(request_id=self.request_id)
        return result


class JSONRPCRequest[ParamsT](StrictRequestModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: StrictInt
    method: str
    params: ParamsT


class MCPToolCall(StrictRequestModel):
    """MCP tool call before JSON-RPC wrapping."""

    name: ToolName | NonEmptyString
    arguments: JsonObject = Field(default_factory=dict)

    @classmethod
    def from_arguments(
        cls,
        tool: ToolName | str | MCPArguments | MCPToolCall,
        arguments: Mapping[str, JsonValue] | None = None,
    ) -> MCPToolCall:
        if isinstance(tool, MCPToolCall | MCPArguments):
            if arguments is not None:
                msg = "arguments cannot be combined with a pre-built tool call"
                raise ValueError(msg)
            return tool if isinstance(tool, MCPToolCall) else tool.to_tool_call()
        if isinstance(arguments, MCPArguments):
            msg = "pass MCPArguments as the first argument"
            raise TypeError(msg)
        if arguments is None:
            return cls(name=tool)
        return cls.model_validate({"name": tool, "arguments": arguments})

    def to_request(self, request_id: int) -> JSONRPCToolCallRequest:
        return JSONRPCToolCallRequest(id=request_id, params=self)


class JSONRPCToolCallRequest(JSONRPCRequest[MCPToolCall]):
    method: Literal["tools/call"] = "tools/call"
