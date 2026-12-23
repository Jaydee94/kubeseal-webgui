import functools

from kubernetes import config


@functools.cache
def ensure_incluster_config() -> None:
    """Load the in-cluster configuration once; a failed load is tried again.

    The client keeps the service account token up to date by itself.
    """
    config.load_incluster_config()
