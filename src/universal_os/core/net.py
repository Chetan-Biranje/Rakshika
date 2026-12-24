"""Outbound URL validation (SSRF protection) and redirect-disabled HTTP helpers."""
from ipaddress import IPv4Address, IPv6Address, ip_address
import socket
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

_METADATA_HOSTS = frozenset({"169.254.169.254", "metadata.google.internal"})


class NoRedirectHandler(HTTPRedirectHandler):
    """Block HTTP redirects on outbound requests to prevent redirect-based SSRF."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if fp is not None:
            fp.close()
        raise HTTPError(req.full_url, code, "Outbound HTTP redirects are disabled.", headers, None)


def _unwrap_ip(addr: IPv4Address | IPv6Address) -> IPv4Address | IPv6Address:
    if isinstance(addr, IPv6Address) and addr.ipv4_mapped is not None:
        return addr.ipv4_mapped
    return addr


def _is_disallowed_ip(addr: IPv4Address | IPv6Address, *, allow_private_and_loopback: bool) -> bool:
    unwrapped = _unwrap_ip(addr)
    if (
        unwrapped.is_link_local
        or unwrapped.is_multicast
        or unwrapped.is_reserved
        or unwrapped.is_unspecified
    ):
        return True
    if not allow_private_and_loopback and (unwrapped.is_private or unwrapped.is_loopback):
        return True
    return False


def validate_outbound_url(
    url: str,
    *,
    allow_http: bool,
    allow_private_and_loopback: bool,
    label: str,
    resolve_dns: bool = True,
) -> str:
    """Validate an outbound HTTP(S) URL and reject forbidden hosts, IPs, and mapped addresses."""
    cleaned = url.strip()
    parsed = urlsplit(cleaned)
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    if parsed.scheme not in allowed_schemes or not parsed.netloc or parsed.username or parsed.password:
        scheme_hint = "HTTP(S)" if allow_http else "HTTPS"
        raise ValueError(f"{label} URL must be a valid {scheme_hint} URL without embedded credentials.")

    host = (parsed.hostname or "").lower()
    if not host:
        raise ValueError(f"{label} URL must include a hostname.")
    if host in _METADATA_HOSTS:
        raise ValueError(f"{label} metadata hosts are forbidden.")
    if not allow_private_and_loopback and (
        host == "localhost"
        or host.endswith(".localhost")
        or host.endswith(".local")
        or host.endswith(".internal")
    ):
        raise ValueError(f"Local and internal {label} hosts are forbidden.")

    try:
        literal = ip_address(host)
    except ValueError:
        literal = None

    if literal is not None:
        if _is_disallowed_ip(literal, allow_private_and_loopback=allow_private_and_loopback):
            raise ValueError(f"{label} target IP address is forbidden.")
        return cleaned

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except OSError:
            infos = []
        for info in infos:
            sockaddr = info[4]
            if not sockaddr:
                continue
            resolved_host = sockaddr[0].split("%", 1)[0]
            try:
                resolved_ip = ip_address(resolved_host)
            except ValueError:
                continue
            if _is_disallowed_ip(resolved_ip, allow_private_and_loopback=allow_private_and_loopback):
                raise ValueError(f"{label} hostname resolves to a forbidden IP address.")

    return cleaned


def open_no_redirect(req: Request, *, timeout: float):
    """Execute an outbound HTTP request with redirects disabled."""
    opener = build_opener(NoRedirectHandler())
    return opener.open(req, timeout=timeout)
