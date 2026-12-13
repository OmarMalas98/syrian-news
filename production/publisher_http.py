from http.client import HTTPSConnection, HTTPException
from ipaddress import ip_address
from socket import create_connection, getaddrinfo, SOCK_STREAM
from time import monotonic
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
import re

MAX_BYTES = 6_000_000
HOST = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")


def canonical_url(value):
    if not isinstance(value, str) or len(value) > 2000 or any(c.isspace() or ord(c) < 32 for c in value.strip()):
        raise ValueError("Invalid URL")
    parts = urlsplit(value.strip())
    if parts.scheme != "https" or not parts.hostname or parts.port not in (None, 443) or parts.username is not None:
        raise ValueError("Use a public HTTPS URL")
    hostname = parts.hostname.encode("idna").decode("ascii")
    if not HOST.fullmatch(hostname):
        raise ValueError("Use a public publisher domain")
    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    query = quote(parts.query, safe="/%?:@!$&'()*+,;=-._~")
    return urlunsplit(("https", hostname, path, query, ""))


def public_addresses(hostname):
    addresses = {ai[4][0] for ai in getaddrinfo(hostname, 443, type=SOCK_STREAM)}
    if not addresses or any(not (ip := ip_address(address)).is_global or ip.is_multicast for address in addresses):
        raise ValueError("Publisher does not resolve exclusively to public addresses")
    return sorted(addresses, key=lambda address: ":" in address)


def download(url, allowed_host):
    deadline = monotonic() + 18
    for _ in range(4):
        parts = urlsplit(canonical_url(url))
        if parts.hostname.removeprefix("www.") != allowed_host:
            raise ValueError("Publisher links must stay on the registered domain")
        addresses = public_addresses(parts.hostname)
        # AICODE-NOTE: Connect to the checked IP, while retaining the publisher
        # hostname for HTTPS certificate validation and SNI.
        for address in addresses[:4]:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError("Publisher request timed out")
            connection = HTTPSConnection(parts.hostname, timeout=min(remaining, 6))
            connection._create_connection = (
                lambda _endpoint, timeout, source_address: create_connection((address, 443), timeout, source_address)
            )
            try:
                path = parts.path + ("?" + parts.query if parts.query else "")
                connection.request("GET", path, headers={"User-Agent": "Mozilla/5.0 (compatible; SyrianNews/0.2)"})
                response = connection.getresponse()
                if response.status in {301, 302, 303, 307, 308}:
                    location = response.getheader("Location")
                    if not location:
                        raise ValueError("Publisher redirect has no destination")
                    url = urljoin(parts.geturl(), location)
                    break
                if response.status != 200:
                    raise ValueError(f"HTTP {response.status}")
                chunks, size = [], 0
                while chunk := response.read1(65536):
                    size += len(chunk)
                    if size > MAX_BYTES or monotonic() > deadline:
                        raise ValueError("Publisher response exceeded its limit")
                    chunks.append(chunk)
                return b"".join(chunks)
            except (OSError, HTTPException) as exc:
                failure = exc
            finally:
                connection.close()
        else:
            raise failure
    raise ValueError("Too many publisher redirects")
