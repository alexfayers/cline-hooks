# ruff: file-ignore[mixed-case-variable-in-class-scope]
from __future__ import annotations

from functools import cached_property
import logging
from typing import TYPE_CHECKING, Any, ClassVar, Self, TypeVar, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from cline_hooks.core.protocol import get_protocol
from cline_hooks.core.vocabulary import CanonicalHook

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

logger = logging.getLogger("hooks.models")

_HookInputT = TypeVar("_HookInputT", bound="HookInput")


class HookFields(BaseModel):
    """Base class for per-hook payload fields, tolerant of unknown input."""

    model_config = ConfigDict(extra="ignore")

    def frontend_kwargs(self) -> dict[str, object]:
        """Extra plugin dispatch kwargs a frontend derives from its own payload.

        Returns:
            The extra kwargs, empty by default.
        """
        return {}


class HookInput(BaseModel):
    """Base class for all hook inputs.

    Subclasses set `hookName` as a class-level default and register
    themselves in `HOOK_INPUTS` via the `hook_input` decorator.
    """

    model_config = ConfigDict(extra="ignore")

    payload_field: ClassVar[str] = ""

    hookName: str
    taskId: str = ""
    workspaceRoots: list[str] = Field(default_factory=list)
    transcriptPath: str = ""
    agentType: str = ""
    agentId: str | None = None
    anchorId: str | None = None
    contextAnchors: list[str] | None = None

    @property
    def stateKey(self) -> str:  # ruff: ignore[invalid-function-name]
        """The per-agent state key: `taskId`, or `taskId:agentId` for a subagent.

        Returns:
            `taskId` alone for the main agent, else `taskId:agentId`.
        """
        return f"{self.taskId}:{self.agentId}" if self.agentId else self.taskId

    @cached_property
    def liveKey(self) -> str | None:  # ruff: ignore[invalid-function-name]
        """The key that tracks this agent's live or finished state under its lead session.

        Returns:
            `stateKey` for a subagent, `<lead session id>:<taskId>` for a teammate whose
            lead is known, else None.
        """
        if self.agentId:
            return self.stateKey
        lead = get_protocol().transcript.team_lead_session_id(self.transcriptPath) if self.transcriptPath else None
        return f"{lead}:{self.taskId}" if lead else None

    @cached_property
    def isTeammate(self) -> bool:  # ruff: ignore[invalid-function-name]
        """True for a split-pane agent-team teammate, which runs as its own session with no agentId."""
        return (
            not self.agentId
            and bool(self.transcriptPath)
            and get_protocol().transcript.is_teammate(self.transcriptPath)
        )

    @classmethod
    def build(cls, data: Mapping[str, Any]) -> Self:
        """Construct an instance from raw hook data, never raising.

        A malformed known field falls back to `model_construct`, which skips
        validation and coercion and keeps the raw value.

        Args:
            data: The raw hook input data.

        Returns:
            A validated instance, or an unvalidated fallback on failure.
        """
        try:
            return cls.model_validate(dict(data))
        except ValidationError:
            logger.warning("Invalid %s data: %s", cls.__name__, dict(data))
            return cls.model_construct(**dict(data))


class PreToolUseFields(HookFields):
    """Fields specific to PreToolUse hooks."""

    toolName: str
    parameters: dict[str, Any]
    rawToolName: str = Field(default="", exclude=True)


class PostToolUseFields(HookFields):
    """Fields specific to PostToolUse hooks."""

    toolName: str
    parameters: dict[str, Any]
    rawToolName: str = Field(default="", exclude=True)
    success: bool
    executionTimeMs: int = 0
    result: str | None = None
    changedPaths: list[str] = Field(default_factory=list)


class TaskStartFields(HookFields):
    """Fields specific to TaskStart hooks."""

    task: str = ""
    source: str = ""


class TaskResumeFields(HookFields):
    """Fields specific to TaskResume hooks."""

    task: str = ""


class TaskCancelFields(HookFields):
    """Fields specific to TaskCancel hooks."""


class TaskCompleteFields(HookFields):
    """Fields specific to TaskComplete hooks."""


class WindDownFields(HookFields):
    """Fields specific to AgentIdle and SessionEnd hooks."""


class UserPromptSubmitFields(HookFields):
    """Fields specific to UserPromptSubmit hooks."""

    userMessage: str = ""


class PreCompactFields(HookFields):
    """Fields specific to PreCompact hooks."""

    conversationLength: int = 0
    estimatedTokens: int = 0


class SubagentStartFields(HookFields):
    """Fields specific to SubagentStart hooks."""


class StopFields(HookFields):
    """Fields specific to Stop hooks."""

    stopHookActive: bool = False
    lastAssistantMessage: str = ""


HOOK_INPUTS: dict[str, type[HookInput]] = {}


def hook_input(hook: CanonicalHook) -> Callable[[type[_HookInputT]], type[_HookInputT]]:
    """Register a HookInput subclass for a canonical hook.

    Derives the payload field name by finding the single field whose
    annotation is a `HookFields` subclass (possibly wrapped in `X | None`).

    Args:
        hook: The canonical hook this input class applies to.

    Returns:
        A decorator that registers the decorated class and returns it unchanged.

    Raises:
        TypeError: If the class does not have exactly one payload field.
    """

    def decorator(cls: type[_HookInputT]) -> type[_HookInputT]:
        HOOK_INPUTS[hook] = cls

        payload_fields: list[str] = []
        for name, field_info in cls.model_fields.items():
            annotation = field_info.annotation
            candidates = get_args(annotation) or (annotation,)
            for candidate in candidates:
                if isinstance(candidate, type) and issubclass(candidate, HookFields):
                    payload_fields.append(name)
                    break

        if len(payload_fields) != 1:
            msg = f"{cls.__name__} must have exactly one HookFields payload field, found {len(payload_fields)}"
            raise TypeError(msg)

        cls.payload_field = payload_fields[0]
        return cls

    return decorator


@hook_input(CanonicalHook.PRE_TOOL_USE)
class HookInputPreToolUse(HookInput):
    """Hook input for PreToolUse events."""

    preToolUse: PreToolUseFields | None = None
    hookName: str = "PreToolUse"


@hook_input(CanonicalHook.POST_TOOL_USE)
class HookInputPostToolUse(HookInput):
    """Hook input for PostToolUse events."""

    postToolUse: PostToolUseFields | None = None
    hookName: str = "PostToolUse"


@hook_input(CanonicalHook.TASK_START)
class HookInputTaskStart(HookInput):
    """Hook input for TaskStart events."""

    taskStart: TaskStartFields | None = None
    hookName: str = "TaskStart"


@hook_input(CanonicalHook.TASK_RESUME)
class HookInputTaskResume(HookInput):
    """Hook input for TaskResume events."""

    taskResume: TaskResumeFields | None = None
    hookName: str = "TaskResume"


@hook_input(CanonicalHook.TASK_CANCEL)
class HookInputTaskCancel(HookInput):
    """Hook input for TaskCancel events."""

    taskCancel: TaskCancelFields | None = None
    hookName: str = "TaskCancel"


@hook_input(CanonicalHook.TASK_COMPLETE)
class HookInputTaskComplete(HookInput):
    """Hook input for TaskComplete events."""

    taskComplete: TaskCompleteFields | None = None
    hookName: str = "TaskComplete"


@hook_input(CanonicalHook.USER_PROMPT_SUBMIT)
class HookInputUserPromptSubmit(HookInput):
    """Hook input for UserPromptSubmit events."""

    userPromptSubmit: UserPromptSubmitFields | None = None
    hookName: str = "UserPromptSubmit"


@hook_input(CanonicalHook.PRE_COMPACT)
class HookInputPreCompact(HookInput):
    """Hook input for PreCompact events."""

    preCompact: PreCompactFields | None = None
    hookName: str = "PreCompact"


@hook_input(CanonicalHook.STOP)
class HookInputStop(HookInput):
    """Hook input for Stop events."""

    stop: StopFields | None = None
    hookName: str = "Stop"


@hook_input(CanonicalHook.AGENT_IDLE)
class HookInputAgentIdle(HookInput):
    """Hook input for AgentIdle events: the agent ended its turn."""

    agentIdle: WindDownFields | None = None
    hookName: str = "AgentIdle"


@hook_input(CanonicalHook.SESSION_END)
class HookInputSessionEnd(HookInput):
    """Hook input for SessionEnd events: the whole session is ending."""

    sessionEnd: WindDownFields | None = None
    hookName: str = "SessionEnd"


@hook_input(CanonicalHook.SUBAGENT_START)
class HookInputSubagentStart(HookInput):
    """Hook input for SubagentStart events: a subagent's or teammate's own start."""

    subagentStart: SubagentStartFields | None = None
    hookName: str = "SubagentStart"


@hook_input(CanonicalHook.SUBAGENT_STOP)
class HookInputSubagentStop(HookInput):
    """Hook input for SubagentStop events: a subagent's or teammate's own Stop."""

    subagentStop: StopFields | None = None
    hookName: str = "SubagentStop"
