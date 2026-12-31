"""Pydantic schema package for Cypher-AI backend.

Modules:

- ``base``: ``BaseSchema``, ``BaseRequest``, and ``validate_request``.
- ``common``: ``ShortText``, ``PaginationRequest``, and ``PaginationMeta``.
- ``response``: response envelopes and endpoint response models.
- ``health``: health and readiness response models.
"""
from backend.core.schemas.base import BaseRequest, BaseSchema, validate_request
from backend.core.schemas.common import (
    PaginationMeta,
    PaginationRequest,
    ShortText,
)
from backend.core.schemas.gene import (
    GeneLookupHistoryData,
    GeneLookupHistoryResponse,
    GeneLookupRecord,
    GeneOverviewData,
    GeneOverviewResponse,
    ProteinData,
    ProteinResponse,
    ProviderResult,
)
from backend.core.schemas.health import (
    HealthResponse,
    LivenessResponse,
    ProviderHealth,
    ProvidersHealthData,
    ProvidersHealthResponse,
    ReadinessResponse,
)
from backend.core.schemas.response import (
    APIInfoData,
    APIInfoResponse,
    APIRootResponse,
    BaseResponse,
    ErrorDetail,
    ErrorResponse,
    MessageData,
)

__all__ = [
    "APIInfoData",
    "APIInfoResponse",
    "APIRootResponse",
    "BaseRequest",
    "BaseResponse",
    "BaseSchema",
    "ErrorDetail",
    "ErrorResponse",
    "GeneLookupHistoryData",
    "GeneLookupHistoryResponse",
    "GeneLookupRecord",
    "GeneOverviewData",
    "GeneOverviewResponse",
    "HealthResponse",
    "LivenessResponse",
    "MessageData",
    "PaginationMeta",
    "PaginationRequest",
    "ProteinData",
    "ProteinResponse",
    "ProviderHealth",
    "ProviderResult",
    "ProvidersHealthData",
    "ProvidersHealthResponse",
    "ReadinessResponse",
    "ShortText",
    "validate_request",
]
