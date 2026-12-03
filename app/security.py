from urllib.parse import urlsplit

from fastapi import HTTPException, Request, status


def require_same_origin(request: Request) -> None:
    """
    Protect cookie-authenticated write endpoints from cross-origin
    browser requests. Requests without Origin remain compatible with
    non-browser API clients.
    """
    fetch_site = request.headers.get("sec-fetch-site", "").lower()

    if fetch_site == "cross-site":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-origin request rejected."
        )

    origin = request.headers.get("origin")

    if origin is None:
        return

    try:
        origin_parts = urlsplit(origin)
        request_parts = urlsplit(str(request.base_url))

        if (
            origin_parts.scheme not in ("http", "https")
            or not origin_parts.hostname
            or origin_parts.username is not None
            or origin_parts.password is not None
            or origin_parts.path != ""
            or origin_parts.query
            or origin_parts.fragment
        ):
            raise ValueError("Invalid Origin header.")

        expected_scheme = request_parts.scheme
        expected_host = request_parts.hostname
        expected_port = request_parts.port
        actual_scheme = origin_parts.scheme
        actual_host = origin_parts.hostname
        actual_port = origin_parts.port

        if expected_port is None:
            expected_port = 443 if expected_scheme == "https" else 80

        if actual_port is None:
            actual_port = 443 if actual_scheme == "https" else 80

        if (
            actual_scheme != expected_scheme
            or actual_host.lower() != expected_host.lower()
            or actual_port != expected_port
        ):
            raise ValueError("Origin does not match request origin.")

    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-origin request rejected."
        )
