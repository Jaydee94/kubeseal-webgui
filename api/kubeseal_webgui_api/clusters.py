"""The clusters a secret can be sealed for.

Every cluster has its own sealed-secrets controller and so its own
certificate: a value sealed with the certificate of one cluster cannot be
unsealed in another. The clusters are configured by an administrator (a JSON
file, see ``KUBESEAL_CLUSTERS_FILE``); a request only names one of them and
never supplies a path.

Without a clusters file there is one cluster called ``default``, sealed with
``KUBESEAL_CERT``: the behaviour before several clusters were supported.
"""

import functools
import hashlib
import re
import ssl
from pathlib import Path
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    TypeAdapter,
    model_validator,
)
from pydantic.alias_generators import to_camel

from kubeseal_webgui_api.app_config import settings

MAX_DNS_LABEL_LENGTH = 63
# Lower case alphanumerics and '-', starting and ending alphanumeric.
DNS_NAME_PART = re.compile(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?")


def is_dns_label(value: str) -> bool:
    """Whether Kubernetes accepts the value as a DNS label (RFC 1123).

    Such a cluster name is safe as a file name and as a ConfigMap key, which
    is what the Helm chart derives from it.
    """
    return len(value) <= MAX_DNS_LABEL_LENGTH and bool(DNS_NAME_PART.fullmatch(value))


def _dns_label(name: str) -> str:
    if not is_dns_label(name):
        raise ValueError("must consist of lower case letters, digits and '-'")
    return name


class ClusterConfigError(RuntimeError):
    """The clusters file is unusable. Raised at start-up, never per request."""


class Cluster(BaseModel):
    """One cluster: where its sealing certificate is and what the API can do."""

    model_config = ConfigDict(
        frozen=True, alias_generator=to_camel, populate_by_name=True
    )

    name: Annotated[str, AfterValidator(_dns_label)]
    # Only an in_cluster entry can leave it out: it then gets KUBESEAL_CERT, the
    # configured certificate or the one fetched from the controller at start-up.
    cert: str = ""
    # The cluster the API runs in. Only for this one the API can list
    # namespaces and read existing SealedSecrets.
    in_cluster: StrictBool = False

    @model_validator(mode="after")
    def _has_cert(self) -> Self:
        if not self.cert and not self.in_cluster:
            raise ValueError("needs a 'cert' (a file path)")
        return self


_CLUSTER_LIST = TypeAdapter(Annotated[list[Cluster], Field(min_length=1)])


@functools.cache
def load_clusters(clusters_file: str, kubeseal_cert: str) -> tuple[Cluster, ...]:
    """Read the clusters of a clusters file. The first one is the default.

    Without a file there is one cluster, sealed with ``kubeseal_cert``. Cached by
    the settings: a changed one is never answered with clusters read under the old.
    """
    if not clusters_file:
        return (Cluster(name="default", cert=kubeseal_cert, in_cluster=True),)
    try:
        clusters = _CLUSTER_LIST.validate_json(Path(clusters_file).read_bytes())
    except (OSError, ValueError) as error:
        raise ClusterConfigError(
            f"cannot read clusters file '{clusters_file}': {error}"
        ) from None
    names = [cluster.name for cluster in clusters]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise ClusterConfigError(f"duplicate cluster names: {', '.join(duplicates)}")
    if sum(cluster.in_cluster for cluster in clusters) > 1:
        raise ClusterConfigError("at most one cluster can have 'inCluster' set")
    return tuple(
        cluster.model_copy(update={"cert": cluster.cert or kubeseal_cert})
        for cluster in clusters
    )


def get_clusters() -> tuple[Cluster, ...]:
    """The clusters, read once per configuration."""
    return load_clusters(settings.kubeseal_clusters_file, settings.kubeseal_cert)


def get_cluster(name: str | None) -> Cluster:
    """The named cluster, or the default one without a name.

    Raises ValueError for an unknown name, which the sealing endpoint answers
    with a 400.
    """
    clusters = get_clusters()
    if not name:
        return clusters[0]
    for cluster in clusters:
        if cluster.name == name:
            return cluster
    known = ", ".join(cluster.name for cluster in clusters)
    raise ValueError(f"Unknown cluster {name!r}. Known clusters: {known}")


def cert_fingerprint(cert_path: str) -> str | None:
    """SHA-256 fingerprint of a PEM certificate, or None if it cannot be read.

    Lets administrators and users check that a cluster entry holds the
    certificate they think it does: a certificate of the wrong cluster seals
    without an error, and fails only when the secret is deployed.
    """
    try:
        der = ssl.PEM_cert_to_DER_cert(Path(cert_path).read_text(encoding="ascii"))
    except (OSError, ValueError):
        return None
    digest = hashlib.sha256(der).hexdigest().upper()
    return ":".join(digest[i : i + 2] for i in range(0, len(digest), 2))
