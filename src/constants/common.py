"""Shared constant values."""

# Default pagination
DEFAULT_PAGE = 1
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

# Email policy (confirmed): block disposable/test domains, but ALLOW any other
# legitimate domain - including clinics' own custom domains (e.g. name@brightsmiledental.com).
# NOTE: yopmail is intentionally NOT blocked - it is allowed for testing.
BLOCKED_EMAIL_DOMAINS: set[str] = {
    "test.com",
    "example.com",
    "example.org",
    "mailinator.com",
    "guerrillamail.com",
    "10minutemail.com",
    "tempmail.com",
    "temp-mail.org",
    "trashmail.com",
    "sharklasers.com",
    "getnada.com",
    "dispostable.com",
    "fakeinbox.com",
    "throwawaymail.com",
    "maildrop.cc",
}

# Domains explicitly allowed even if they resemble disposable ones (testing convenience).
EMAIL_DOMAIN_EXCEPTIONS: set[str] = {
    "yopmail.com",
}
