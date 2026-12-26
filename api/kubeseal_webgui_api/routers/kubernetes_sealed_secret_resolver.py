import logging
from typing import Any

from kubernetes import client

from kubeseal_webgui_api.logging_utils import LOGGER_NAME
from kubeseal_webgui_api.routers.kubernetes_utils import ensure_incluster_config
from kubeseal_webgui_api.routers.models import ExistingSealedSecret

LOGGER = logging.getLogger(LOGGER_NAME)


def kubernetes_sealed_secret_resolver(namespace: str) -> list[ExistingSealedSecret]:
    """Retrieve SealedSecrets and their keys for a namespace from the cluster."""
    ensure_incluster_config()
    custom_objects_api = client.CustomObjectsApi()

    LOGGER.debug("Resolving in-cluster SealedSecrets for namespace '%s'", namespace)
    sealed_secret_list: Any = custom_objects_api.list_namespaced_custom_object(
        group="bitnami.com",
        version="v1alpha1",
        namespace=namespace,
        plural="sealedsecrets",
    )

    # The shape is defined by the SealedSecret CRD; anything else is an error of
    # the request.
    resolved_sealed_secrets = [
        ExistingSealedSecret(
            name=item["metadata"]["name"],
            keys=sorted(item["spec"].get("encryptedData") or {}),
        )
        for item in sealed_secret_list["items"]
    ]
    LOGGER.info(
        "Resolved %d in-cluster SealedSecrets for namespace '%s'",
        len(resolved_sealed_secrets),
        namespace,
    )
    return sorted(resolved_sealed_secrets, key=lambda sealed_secret: sealed_secret.name)
