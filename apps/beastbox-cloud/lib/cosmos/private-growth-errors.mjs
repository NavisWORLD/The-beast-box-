"""Credential-free diagnostics for the opt-in private growth worker."""


def safe_private_growth_error(error):
    """Return only bounded class/code/status fields, never message or URL."""
    name = getattr(error, "name", None)
    code = getattr(error, "code", None)
    status = getattr(error, "statusCode", None)
    if not isinstance(status, int):
        status = getattr(error, "status", None)
    safe_name = name if isinstance(name, str) and name.replace("_", "").replace("-", "").isalnum() and len(name) <= 64 else "Error"
    safe_code = code if isinstance(code, str) and code.replace("_", "").replace("-", "").isalnum() and len(code) <= 64 else None
    safe_status = status if isinstance(status, int) and 100 <= status <= 599 else None
    return {"error_name": safe_name, "error_code": safe_code, "http_status": safe_status}
