class IdentityError(Exception):
    """Base exception for identity use cases."""


class EmailAlreadyExistsError(IdentityError):
    pass


class InvalidCredentialsError(IdentityError):
    pass


class InvalidResetTokenError(IdentityError):
    pass


class RelationshipError(IdentityError):
    pass


class DomainError(Exception):
    """Base exception for reusable application-domain failures."""


class ResourceNotFoundError(DomainError):
    pass


class PermissionDeniedError(DomainError):
    pass


class ConflictError(DomainError):
    pass


class DomainValidationError(DomainError):
    pass
