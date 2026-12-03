"""Consume short-lived credentials stored in the Django cache."""

from django.core.cache import caches
from django_redis.cache import RedisCache


def consume_cached_credential(key: str, ttl: int):
    backend = caches["default"]
    if isinstance(backend, RedisCache):
        # Use Django's key prefix/version and serializer with the Redis primary.
        raw = backend.client.get_client(write=True).getdel(backend.make_key(key))
        return backend.client.decode(raw) if raw is not None else None

    # LocMem and other caches with atomic add: retain the claim for the full TTL.
    # Check existence first so invalid codes do not allocate a claim key.
    if backend.get(key) is None or not backend.add(f"dms_auth_consumed:{key}", True, timeout=ttl):
        return None
    value = backend.get(key)
    backend.delete(key)
    return value
