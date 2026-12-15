"""Strict, versioned declarative tests for the standalone runner."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


def _local_schema(value: Any) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "$id" or (
                key in {"$ref", "$dynamicRef"}
                and (not isinstance(item, str) or not item.startswith("#"))
            ):
                raise ValueError("Schemas may use fragment references only, without $id")
            _local_schema(item)
    elif isinstance(value, list):
        for item in value:
            _local_schema(item)


class Expectations(_Contract):
    """Deterministic assertions; every configured assertion must pass.

    Parameters
    ----------
    equals : str or None
        Exact, case-sensitive text equality.
    contains, not_contains : list[str]
        Required and forbidden text substrings, without normalization.
    tool : str or None
        Name that must appear in the target's reported tool list.
    json_schema : dict or bool or None
        Draft 2020-12 schema for the target's data, using local references only.
    """

    equals: str | None = None
    contains: list[str] = Field(default_factory=list)
    not_contains: list[str] = Field(default_factory=list)
    tool: str | None = Field(default=None, min_length=1)
    json_schema: dict[str, Any] | bool | None = None

    @model_validator(mode="after")
    def _valid_assertions(self) -> Expectations:
        if (
            self.equals is None
            and not self.contains
            and not self.not_contains
            and self.tool is None
            and self.json_schema is None
        ):
            raise ValueError("Each test needs at least one assertion")
        if any(not value.strip() for value in self.contains + self.not_contains):
            raise ValueError("Substring assertions must not be blank")
        if self.tool is not None and not self.tool.strip():
            raise ValueError("Tool name must not be blank")
        if self.json_schema is not None:
            _local_schema(self.json_schema)
            try:
                Draft202012Validator.check_schema(self.json_schema)
            except Exception as exc:
                raise ValueError("Invalid Draft 2020-12 schema") from exc
        return self


class TestCase(_Contract):
    """One input and its assertions.

    Parameters
    ----------
    name : str
        Unique test identifier.
    input : str
        Text passed to the target callable.
    expect : Expectations
        Required assertions.
    critical : bool
        Include this test in the separate critical pass-rate gate.
    """

    name: str = Field(min_length=1)
    input: str
    expect: Expectations
    critical: bool = False

    @field_validator("name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Test names must not be blank")
        return value


class ReleaseConfig(_Contract):
    """Pass-rate thresholds for all tests and the critical subset.

    Parameters
    ----------
    min_pass_rate : float
        Minimum fraction of all tests passing.
    critical_cases : float
        Minimum fraction of critical tests passing; defaults to all.
    """

    min_pass_rate: float = Field(default=1.0, ge=0, le=1)
    critical_cases: float = Field(default=1.0, ge=0, le=1)


class RunConfig(_Contract):
    """A nonempty test plan and a trusted local target reference.

    Parameters
    ----------
    version : Literal[1]
        Configuration version.
    target : str
        Python file path and callable name, separated by a colon.
    tests : list[TestCase]
        Tests executed in listed order.
    release : ReleaseConfig
        Aggregate release thresholds.
    """

    version: Literal[1] = 1
    target: str = Field(min_length=1)
    tests: list[TestCase] = Field(min_length=1)
    release: ReleaseConfig = Field(default_factory=ReleaseConfig)

    @model_validator(mode="after")
    def _unique_tests(self) -> RunConfig:
        names = [test.name for test in self.tests]
        if len(names) != len(set(names)):
            raise ValueError("Test names must be unique")
        path, separator, function = self.target.rpartition(":")
        if not separator or not path.endswith(".py") or not function.isidentifier():
            raise ValueError("Target must be a Python file and function: target.py:respond")
        return self


class _UniqueLoader(yaml.SafeLoader):
    pass


def _mapping(loader: _UniqueLoader, node: yaml.MappingNode) -> dict:
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=True)
        if key in result:
            raise ValueError("Duplicate YAML keys are not allowed")
        result[key] = loader.construct_object(value_node, deep=True)
    return result


_UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def load_config(path: Path) -> RunConfig:
    """Read YAML without executing constructors or accepting duplicate keys.

    Parameters
    ----------
    path : Path
        UTF-8 configuration file.

    Returns
    -------
    RunConfig
        Validated configuration; invalid input raises an exception.
    """
    return RunConfig.model_validate(
        yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueLoader)
    )
