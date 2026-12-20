"""Explicit server error classification for recoverable vs fatal request failures."""


class VDServerError(Exception):
    """Base class for explicitly classified server errors."""


class _Reasoned(VDServerError):
    def __init__(self, reason: str, **details):
        super().__init__(reason)
        self.reason = reason
        self.details = details


class BusinessRejected(_Reasoned):
    """Decoded request violates a recoverable business rule; no state was committed."""


class SessionIdentityError(_Reasoned):
    """Authenticated identity/owner mismatch; the TCP session must be terminated."""


class SessionPhaseError(_Reasoned):
    """Request arrived outside its permitted connection phase; drop without commit."""


class AmbiguousGameplayEvent(_Reasoned):
    """One decoded frame ambiguously matches a gameplay rule; do not guess or advance."""
