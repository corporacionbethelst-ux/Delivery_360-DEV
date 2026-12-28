"""Side-effect-free authentication configuration shared with release preflight."""

from types import MappingProxyType

DEFAULT_SECRET_KEY = "CHANGE-THIS-SECRET-KEY-IN-PRODUCTION-MIN-32-CHARS-RANDOM!"
JWT_SECRET_MINIMUM_LENGTHS = MappingProxyType({"HS256": 32, "HS384": 48, "HS512": 64})


def is_default_secret(value):
    return value == DEFAULT_SECRET_KEY


def validate_jwt_algorithm(value):
    if not isinstance(value, str) or value not in JWT_SECRET_MINIMUM_LENGTHS:
        raise ValueError("Only explicitly configured HMAC JWT algorithms are supported")
    return value


def validate_auth_configuration(
    secret, algorithm, environment, access_minutes, refresh_days
):
    minimum = JWT_SECRET_MINIMUM_LENGTHS[validate_jwt_algorithm(algorithm)]
    if environment == "production" and (
        len(secret.strip()) < minimum
        or is_default_secret(secret)
        or secret != secret.strip()
    ):
        raise ValueError(
            "Production requires a non-default SECRET_KEY with sufficient length for its JWT algorithm"
        )
    if access_minutes <= 0 or refresh_days <= 0:
        raise ValueError("JWT lifetimes must be positive")
