"""Settings read from the environment, then `config.toml`, then the defaults.

Only the settings in `ENV_SETTINGS` are read from an environment variable, `CLINE_HOOKS_<NAME>`.
Those in `DEPRECATED_ENV` still read theirs where `config.toml` leaves them unset, with a warning.
"""

from __future__ import annotations

import functools
import logging
import os
from pathlib import Path  # ruff: ignore[typing-only-standard-library-import]
from typing import Annotated, Any, ClassVar

from pydantic import BeforeValidator, Field, PositiveInt, ValidationError, field_validator
from pydantic_settings import (
    BaseSettings,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

from cline_hooks.state.config_file import ENV_PREFIX, config_file, env_name, is_true

logger = logging.getLogger("hooks.settings")

ENV_SETTINGS = frozenset({"frontend", "data_dir"})
DEPRECATED_ENV = {
    "push_block_markers": '["<name>", ...]',
    "max_memory_mb": "<megabytes>",
    "dev_bin_dir": '"<directory>"',
}
_DEFAULT_MAX_MEMORY_MB = 640


class _ConfigFileSource(TomlConfigSettingsSource):
    """The `config.toml` source, empty where the file is unreadable."""

    unreadable = False

    def __init__(self, settings_cls: type[BaseSettings]) -> None:
        try:
            super().__init__(settings_cls, toml_file=config_file())
        except (OSError, ValueError) as error:
            logger.warning("ignoring %s: %s", config_file(), error)
            self.unreadable = True

    def __call__(self) -> dict[str, Any]:
        return {} if self.unreadable else super().__call__()


class _EnvSource(EnvSettingsSource):
    """The environment source, reading only the exact `CLINE_HOOKS_<NAME>` variable of each `ENV_SETTINGS` entry."""

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:  # ruff: ignore[any-type]
        value = self.env_vars.get(env_name(field_name)) if field_name in ENV_SETTINGS else None
        return value, env_name(field_name), False


class _DeprecatedEnvSource(PydanticBaseSettingsSource):
    """The `CLINE_HOOKS_<NAME>` variable of each `DEPRECATED_ENV` setting that `config.toml` leaves unset."""

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:  # ruff: ignore[any-type]
        return None, env_name(field_name), False

    def __call__(self) -> dict[str, Any]:
        configured = _ConfigFileSource(self.settings_cls)()
        values: dict[str, Any] = {}
        for name in DEPRECATED_ENV.keys() - configured.keys():
            if raw := os.environ.get(env_name(name)):
                values[name] = raw.split(",") if name == "push_block_markers" else raw
        return values


class _Dropping(PydanticBaseSettingsSource):
    """Wraps a source and leaves out the settings in `Settings.dropped`."""

    def __init__(self, settings_cls: type[BaseSettings], source: PydanticBaseSettingsSource) -> None:
        super().__init__(settings_cls)
        self._source = source

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:  # ruff: ignore[any-type]
        return self._source.get_field_value(field, field_name)

    def __call__(self) -> dict[str, Any]:
        return {name: value for name, value in self._source().items() if name not in Settings.dropped}


class Settings(BaseSettings):
    """Every cline-hooks setting."""

    model_config = SettingsConfigDict(extra="ignore", env_prefix=ENV_PREFIX, env_ignore_empty=True, case_sensitive=True)

    dropped: ClassVar[set[str]] = set()

    push_block_markers: tuple[str, ...] = Field(
        default=(),
        description="File or directory names. `git push` is blocked in a repo with one of them at or above its root.",
    )
    max_memory_mb: PositiveInt = Field(
        default=_DEFAULT_MAX_MEMORY_MB,
        description="Data-segment cap in MB for one hook process and its git commands.",
    )
    frontend: str = Field(
        default="",
        description="The assistant to load. Empty, it is detected from the payload.",
    )
    data_dir: Path | None = Field(
        default=None,
        description="Where state files and the log live. Unset, the state folder of cline-hooks.",
    )
    dev_bin_dir: Path | None = Field(
        default=None,
        description="Directory searched first for `cline-hook` on install, even inside a virtual environment.",
    )
    server: Annotated[bool, BeforeValidator(is_true)] = Field(
        default=False,
        description="On Linux, send each hook event to the hook server, which `cline-hook` starts where none runs.",
    )

    @field_validator("data_dir")
    @classmethod
    def _absolute(cls, value: Path | None) -> Path | None:
        """Expand ``~`` in ``value``.

        Returns:
            ``value`` with ``~`` expanded.

        Raises:
            ValueError: ``value`` is not an absolute path.
        """
        if value is None:
            return None
        if not (expanded := value.expanduser()).is_absolute():
            raise ValueError(f"expected an absolute path, got {value}")
        return expanded

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Return the sources, the environment before `config.toml` before the deprecated variables."""
        return (
            _Dropping(settings_cls, _EnvSource(settings_cls)),
            _Dropping(settings_cls, _ConfigFileSource(settings_cls)),
            _Dropping(settings_cls, _DeprecatedEnvSource(settings_cls)),
        )


def deprecation_warnings() -> list[str]:
    """Return a warning for each set variable in `DEPRECATED_ENV`: to remove it, or to move it to `config.toml`."""
    configured = _ConfigFileSource(Settings)()
    return [
        f"{env_name(name)} is ignored: {config_file()} sets `{name}`, so remove the variable"
        if name in configured
        else f"{env_name(name)} is deprecated: set `{name} = {example}` in {config_file()}"
        for name, example in DEPRECATED_ENV.items()
        if os.environ.get(env_name(name))
    ]


def settings_export() -> dict[str, Any]:
    """Return the path of `config.toml` and the JSON schema of its settings, for `llm-prompts settings`."""
    return {"config_file": str(config_file()), "schema": Settings.model_json_schema()}


@functools.cache
def load_settings() -> Settings:
    """Return the settings, read once per process.

    A setting whose environment or `config.toml` value is unusable gets its default.
    """
    for warning in deprecation_warnings():
        logger.warning("%s", warning)
    Settings.dropped = set()
    while True:
        try:
            return Settings()
        except ValidationError as error:
            from_env = _EnvSource(Settings)() | _DeprecatedEnvSource(Settings)()
            for problem in error.errors():
                name = str(problem["loc"][0])
                source = env_name(name) if name in from_env else str(config_file())
                logger.warning("ignoring %s from %s: %s", name, source, problem["msg"])
                Settings.dropped.add(name)
