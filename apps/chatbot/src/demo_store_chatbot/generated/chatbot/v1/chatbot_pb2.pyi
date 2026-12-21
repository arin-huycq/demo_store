from google.protobuf.internal import containers as _containers
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class RoutingMode(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ROUTING_MODE_UNSPECIFIED: _ClassVar[RoutingMode]
    GENERAL_ONLY: _ClassVar[RoutingMode]
    FULL: _ClassVar[RoutingMode]

class MessageRole(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    MESSAGE_ROLE_UNSPECIFIED: _ClassVar[MessageRole]
    USER: _ClassVar[MessageRole]
    ASSISTANT: _ClassVar[MessageRole]

class AnswerSource(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ANSWER_SOURCE_UNSPECIFIED: _ClassVar[AnswerSource]
    FAQ: _ClassVar[AnswerSource]
    CACHE: _ClassVar[AnswerSource]
    BUSINESS: _ClassVar[AnswerSource]
    RAG: _ClassVar[AnswerSource]
    GENERAL: _ClassVar[AnswerSource]

class ModelOperation(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    MODEL_OPERATION_UNSPECIFIED: _ClassVar[ModelOperation]
    GENERATION: _ClassVar[ModelOperation]
    EMBEDDING: _ClassVar[ModelOperation]
    VISION: _ClassVar[ModelOperation]

ROUTING_MODE_UNSPECIFIED: RoutingMode
GENERAL_ONLY: RoutingMode
FULL: RoutingMode
MESSAGE_ROLE_UNSPECIFIED: MessageRole
USER: MessageRole
ASSISTANT: MessageRole
ANSWER_SOURCE_UNSPECIFIED: AnswerSource
FAQ: AnswerSource
CACHE: AnswerSource
BUSINESS: AnswerSource
RAG: AnswerSource
GENERAL: AnswerSource
MODEL_OPERATION_UNSPECIFIED: ModelOperation
GENERATION: ModelOperation
EMBEDDING: ModelOperation
VISION: ModelOperation

class Message(_message.Message):
    __slots__ = ("message_id", "role", "content")
    MESSAGE_ID_FIELD_NUMBER: _ClassVar[int]
    ROLE_FIELD_NUMBER: _ClassVar[int]
    CONTENT_FIELD_NUMBER: _ClassVar[int]
    message_id: str
    role: MessageRole
    content: str
    def __init__(
        self,
        message_id: _Optional[str] = ...,
        role: _Optional[_Union[MessageRole, str]] = ...,
        content: _Optional[str] = ...,
    ) -> None: ...

class GenerateReplyRequest(_message.Message):
    __slots__ = (
        "request_id",
        "attempt",
        "conversation_id",
        "assistant_code",
        "question",
        "history",
        "routing_mode",
    )
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    ATTEMPT_FIELD_NUMBER: _ClassVar[int]
    CONVERSATION_ID_FIELD_NUMBER: _ClassVar[int]
    ASSISTANT_CODE_FIELD_NUMBER: _ClassVar[int]
    QUESTION_FIELD_NUMBER: _ClassVar[int]
    HISTORY_FIELD_NUMBER: _ClassVar[int]
    ROUTING_MODE_FIELD_NUMBER: _ClassVar[int]
    request_id: str
    attempt: int
    conversation_id: str
    assistant_code: str
    question: str
    history: _containers.RepeatedCompositeFieldContainer[Message]
    routing_mode: RoutingMode
    def __init__(
        self,
        request_id: _Optional[str] = ...,
        attempt: _Optional[int] = ...,
        conversation_id: _Optional[str] = ...,
        assistant_code: _Optional[str] = ...,
        question: _Optional[str] = ...,
        history: _Optional[_Iterable[_Union[Message, _Mapping]]] = ...,
        routing_mode: _Optional[_Union[RoutingMode, str]] = ...,
    ) -> None: ...

class ModelUsage(_message.Message):
    __slots__ = (
        "operation",
        "provider",
        "model",
        "latency_ms",
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
    )
    OPERATION_FIELD_NUMBER: _ClassVar[int]
    PROVIDER_FIELD_NUMBER: _ClassVar[int]
    MODEL_FIELD_NUMBER: _ClassVar[int]
    LATENCY_MS_FIELD_NUMBER: _ClassVar[int]
    PROMPT_TOKENS_FIELD_NUMBER: _ClassVar[int]
    COMPLETION_TOKENS_FIELD_NUMBER: _ClassVar[int]
    TOTAL_TOKENS_FIELD_NUMBER: _ClassVar[int]
    operation: ModelOperation
    provider: str
    model: str
    latency_ms: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    def __init__(
        self,
        operation: _Optional[_Union[ModelOperation, str]] = ...,
        provider: _Optional[str] = ...,
        model: _Optional[str] = ...,
        latency_ms: _Optional[int] = ...,
        prompt_tokens: _Optional[int] = ...,
        completion_tokens: _Optional[int] = ...,
        total_tokens: _Optional[int] = ...,
    ) -> None: ...

class GenerateReplyResponse(_message.Message):
    __slots__ = ("request_id", "attempt", "content", "source", "latency_ms", "usage")
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    ATTEMPT_FIELD_NUMBER: _ClassVar[int]
    CONTENT_FIELD_NUMBER: _ClassVar[int]
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    LATENCY_MS_FIELD_NUMBER: _ClassVar[int]
    USAGE_FIELD_NUMBER: _ClassVar[int]
    request_id: str
    attempt: int
    content: str
    source: AnswerSource
    latency_ms: int
    usage: _containers.RepeatedCompositeFieldContainer[ModelUsage]
    def __init__(
        self,
        request_id: _Optional[str] = ...,
        attempt: _Optional[int] = ...,
        content: _Optional[str] = ...,
        source: _Optional[_Union[AnswerSource, str]] = ...,
        latency_ms: _Optional[int] = ...,
        usage: _Optional[_Iterable[_Union[ModelUsage, _Mapping]]] = ...,
    ) -> None: ...
