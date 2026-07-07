"""Centralized user-facing response messages."""


class Messages:
    # Generic
    SUCCESS = "Success"
    CREATED = "Created successfully"
    INTERNAL_ERROR = "Internal server error"
    VALIDATION_ERROR = "Validation error"
    NOT_FOUND = "Resource not found"

    # Auth
    NOT_AUTHENTICATED = "Not authenticated"
    INVALID_TOKEN = "Invalid or expired token"
    INVALID_CREDENTIALS = "Invalid email or password"
    EMAIL_ALREADY_REGISTERED = "An account with this email already exists"
    REGISTERED = "Account created successfully"
    LOGGED_IN = "Logged in successfully"

    # Health
    HEALTHY = "Service is healthy"
