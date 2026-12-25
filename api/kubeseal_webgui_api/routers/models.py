from enum import Enum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel


class WebGuiConfig(BaseModel):
    kubeseal_version: str
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ClusterInfo(BaseModel):
    """A cluster a secret can be sealed for, as the UI needs to know it."""

    name: str
    in_cluster: bool
    # SHA-256 of the sealing certificate, to compare with the cluster's own.
    fingerprint: str | None = None
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class KeyValuePair(BaseModel):
    key: str
    value: str


class ExistingSealedSecret(BaseModel):
    name: str
    keys: list[str]


class Secret(BaseModel):
    key: str
    value: str | None = None
    file: str | None = None

    @model_validator(mode="after")
    def value_or_file_set(self: Self) -> Self:
        if self.file is not None and self.value is not None:
            raise ValueError("Only one field of 'value' or 'file' can be used")
        if self.file is None and self.value is None:
            raise ValueError("One field of 'value' or 'file' has to be set")
        return self


class Scope(str, Enum):
    STRICT = "strict"
    CLUSTER_WIDE = "cluster-wide"
    NAMESPACE_WIDE = "namespace-wide"

    def needs_name(self: Self) -> bool:
        return self not in (Scope.CLUSTER_WIDE, Scope.NAMESPACE_WIDE)

    def needs_namespace(self: Self) -> bool:
        return self is not Scope.CLUSTER_WIDE


# Every entry starts a kubeseal process, so one request must not ask for
# any number of them.
MAX_SECRET_ENTRIES = 500


class Data(BaseModel):
    # The name of the secret, not a secret value. The JSON key stays "secret";
    # the attribute is called `name` so that neither readers nor static
    # analysis mistake it for sensitive data (the values live in `secrets`).
    name: str | None = Field(default=None, alias="secret")
    namespace: str | None = None
    # Which cluster's certificate seals the secrets. Without it: the first
    # configured cluster.
    cluster: str | None = None
    secrets: list[Secret] = Field(max_length=MAX_SECRET_ENTRIES)
    scope: Scope | None = None
