"""Settings read from the environment, then `config.toml`, then the defaults.

Each setting has an environment variable, `CLINE_HOOKS_<NAME>`.
"""

from __future__ import annotations

import functools
import logging
from pathlib import Path  # ruff: ignore[typing-only-standard-library-import]
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import Field, ValidationError, field_validator
from pydantic_settings import (
    BaseSettings,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

from cline_hooks.state.config_file import ENV_PREFIX, FALSE_VALUES, TRUE_VALUES, config_file, env_name

if TYPE_CHECKING:
    from pydantic.config import JsonDict

logger = logging.getLogger("hooks.settings")


def _env(name: str) -> JsonDict:
    return {"env": env_name(name)}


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
    """The environment source, reading only the exact upper-case `CLINE_HOOKS_<NAME>` variable of each setting."""

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:  # ruff: ignore[any-type]
        return self.env_vars.get(env_name(field_name)), env_name(field_name), False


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

    server: bool = Field(
        default=False,
        description="Send each hook event on Linux to the hook server, which `cline-hook` starts where none runs.",
        json_schema_extra=_env("server"),
    )
    frontend: str = Field(
        default="",
        description="The assistant to load. Empty, it is detected from the payload.",
        json_schema_extra=_env("frontend"),
    )
    data_dir: Path | None = Field(
        default=None,
        description="Where state files and the log live. Unset, the state folder of cline-hooks.",
        json_schema_extra=_env("data_dir"),
    )

    @field_validator("server", mode="before")
    @classmethod
    def _switch(cls, value: object) -> object:
        """Turn a switch word into a bool, accepting only the words `cline_hooks.__main__` reads the same way.

        Returns:
            The bool of a switch word, or ``value`` itself where it is a bool or an int.

        Raises:
            ValueError: ``value`` is not a bool, an int or a switch word.
        """
        if isinstance(value, int):
            return value
        if isinstance(value, str) and (word := value.strip().lower()) in TRUE_VALUES | FALSE_VALUES:
            return word in TRUE_VALUES
        raise ValueError(f"expected true, false or one of {', '.join(sorted(TRUE_VALUES | FALSE_VALUES))}")

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Return the sources, the environment before `config.toml`."""
        return (
            _Dropping(settings_cls, _EnvSource(settings_cls)),
            _Dropping(settings_cls, _ConfigFileSource(settings_cls)),
        )


@functools.cache
def load_settings() -> Settings:
    """Return the settings, read once per process.

    A setting whose environment or `config.toml` value is unusable gets its default.
    """
    Settings.dropped = set()
    while True:
        try:
            return Settings()
        except ValidationError as error:
            from_env = _EnvSource(Settings)()
            for problem in error.errors():
                name = str(problem["loc"][0])
                source = env_name(name) if name in from_env else str(config_file())
                logger.warning("ignoring %s from %s: %s", name, source, problem["msg"])
                Settings.dropped.add(name)


def settings_schema() -> dict[str, Any]:
    """Return the JSON schema of the settings, with the environment variable of each one."""
    return Settings.model_json_schema()
