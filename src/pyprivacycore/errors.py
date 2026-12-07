class PrivacyError(Exception):
    """Base error for pyprivacycore."""


class RegistryError(PrivacyError):
    """A processing-activity declaration is malformed."""
