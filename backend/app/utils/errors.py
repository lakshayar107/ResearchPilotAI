"""Domain errors with stable codes the frontend can map to friendly messages."""


class ResearchPilotError(Exception):
    status_code = 400

    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


class InvalidDocumentError(ResearchPilotError):
    status_code = 422


class DuplicateDocumentError(ResearchPilotError):
    status_code = 409


class NotFoundError(ResearchPilotError):
    status_code = 404


class ServiceUnavailableError(ResearchPilotError):
    status_code = 503
