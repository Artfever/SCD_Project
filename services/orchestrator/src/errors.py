"""Errors that reach a caller. Their messages are written for users, never internal detail."""


class OrchestratorError(Exception):
    status = 500


class ProfileRequiredError(OrchestratorError):
    status = 400


class NotFoundError(OrchestratorError):
    status = 404


class ConflictError(OrchestratorError):
    status = 409


class RejectedError(OrchestratorError):
    """The input rail or another module refused what the user sent."""

    status = 422


class TooManyRunsError(OrchestratorError):
    status = 429


class UnavailableError(OrchestratorError):
    status = 503


class RunFailedError(Exception):
    """Ends a run with a message the user may read."""


class BudgetExhaustedError(Exception):
    """The user declined to go over the budget."""
