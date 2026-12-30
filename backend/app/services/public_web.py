"""Anonymous, size-limited public HTTP reads with DNS pinning on every hop."""

import ipaddress
import re
import socket
import time
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

import urllib3
from bs4 import BeautifulSoup

LIMIT = 2_000_000
HTML = {"text/html", "application/xhtml+xml"}


class ImportProblem(ValueError):
    """Safe, user-facing failure."""


def public_ip(value):
    addr = ipaddress.ip_address(value)
    if (
        not addr.is_global
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_loopback
        or addr.is_link_local
        or (
            addr.version == 6
            and (
                addr.ipv4_mapped
                or addr.sixtofour
                or addr.teredo
                or addr in ipaddress.ip_network("64:ff9b::/96")
            )
        )
    ):
        raise ImportProblem("Only public internet addresses are allowed.")
    return str(addr)


def clean_url(url):
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        if (
            len(url) > 2048
            or re.search(r"[\s\\\x00-\x1f\x7f]", url)
            or parts.scheme not in {"http", "https"}
            or parts.username is not None
            or parts.port not in (None, 443 if parts.scheme == "https" else 80)
            or not re.fullmatch(r"[a-z0-9.-]{1,253}", host)
            or "." not in host
            or host.endswith((".local", ".localhost", ".internal", ".home", ".lan"))
        ):
            raise ValueError
    except (ValueError, UnicodeError):
        raise ImportProblem(
            "Enter a public HTTP or HTTPS URL without credentials or custom ports."
        ) from None
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        public_ip(host)
    return urlunsplit((parts.scheme, host, parts.path or "/", parts.query, ""))


def resolve(host, port):
    # Reject mixed public/private answers. Never pass the hostname to connect().
    ips = [
        public_ip(info[4][0])
        for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ]
    if not ips:
        raise ImportProblem("The site address could not be resolved.")
    return next((ip for ip in ips if ":" not in ip), ips[0])


def read_body(response, deadline):
    size = response.headers.get("Content-Length")
    if size and (not size.isdecimal() or len(size) > 10 or int(size) > LIMIT):
        raise ImportProblem("The response exceeds the 2 MB import limit.")
    if response.headers.get("Content-Encoding", "identity").lower() != "identity":
        raise ImportProblem("This server requires an unsupported content encoding.")
    data = bytearray()
    while len(data) <= LIMIT:
        if time.monotonic() > deadline:
            raise ImportProblem("The website took too long. Retry later.")
        block = response.read1(65536, decode_content=False)
        if not block:
            return bytes(data)
        data.extend(block)
    raise ImportProblem("The response exceeds the 2 MB import limit.")


def fetch(url, accepted, *, fixed_host=None):
    deadline = time.monotonic() + 20
    for _ in range(5):
        url = clean_url(url)
        parts = urlsplit(url)
        host = parts.hostname
        if fixed_host and host != fixed_host:
            raise ImportProblem("Unexpected service redirect.")
        tls = parts.scheme == "https"
        try:
            ip = resolve(host, 443 if tls else 80)
            if time.monotonic() > deadline:
                raise ImportProblem("The website took too long. Retry later.")
            pool = (
                urllib3.HTTPSConnectionPool(
                    ip,
                    server_hostname=host,
                    assert_hostname=host,
                    cert_reqs="CERT_REQUIRED",
                )
                if tls
                else urllib3.HTTPConnectionPool(ip)
            )
            target = quote(
                parts.path + ("?" + parts.query if parts.query else ""),
                safe="/?&=+%:;@,-._~!$'()*",
            )
            with (
                pool,
                pool.urlopen(
                    "GET",
                    target,
                    headers={
                        "Host": host,
                        "User-Agent": "SecondBrain/1.0 (article reader)",
                        "Accept-Encoding": "identity",
                    },
                    redirect=False,
                    retries=False,
                    timeout=urllib3.Timeout(connect=5, read=7),
                    preload_content=False,
                ) as response,
            ):
                if response.status in {301, 302, 303, 307, 308}:
                    location = response.headers.get("Location", "")
                    if not location or re.search(r"[\x00-\x20\\]", location):
                        raise ImportProblem("Invalid redirect.")
                    url = urljoin(url, location)
                    if tls and urlsplit(url).scheme != "https":
                        raise ImportProblem("Unsafe redirect.")
                    continue
                if response.status in (401, 402, 403, 451):
                    raise ImportProblem(
                        "Access is restricted. Use a publicly available source."
                    )
                if response.status == 429:
                    raise ImportProblem(
                        "The site is rate limiting imports. Retry later."
                    )
                if fixed_host == "www.youtube.com" and response.status in (
                    400,
                    404,
                    410,
                ):
                    raise ImportProblem(
                        "This video is unavailable or unsupported. Check the link or paste an authorized transcript."
                    )
                if response.status != 200:
                    raise ImportProblem(
                        "Source unavailable. Check the link or retry later."
                    )
                mime = (
                    response.headers.get("Content-Type", "")
                    .split(";")[0]
                    .lower()
                    .strip()
                )
                if mime not in accepted:
                    raise ImportProblem("Unsupported content type for this source.")
                return read_body(response, deadline), url, mime
        except (OSError, urllib3.exceptions.HTTPError):
            raise ImportProblem(
                "The source could not be reached securely. Check the URL and retry."
            ) from None
    raise ImportProblem("Too many redirects.")


def article(url):
    data, final, _ = fetch(url, HTML)
    soup = BeautifulSoup(data, "html.parser")
    if soup.select_one('[class*="paywall" i], [id*="paywall" i]') or re.search(
        rb'"isAccessibleForFree"\s*:\s*"?false', data, re.IGNORECASE
    ):
        raise ImportProblem("This article appears to require a subscription.")

    def meta(key):
        tag = soup.find("meta", attrs={"property": key}) or soup.find(
            "meta", attrs={"name": key}
        )
        return str(tag.get("content", "")).strip()[:300] if tag else ""

    header = soup.find("h1") or soup.title
    title = meta("og:title") or (header.get_text(" ", strip=True) if header else "")
    info = {
        "publisher": meta("og:site_name") or urlsplit(final).hostname,
        "author": meta("author"),
        "published": meta("article:published_time"),
    }
    for tag in soup.select(
        'script,style,nav,aside,footer,form,iframe,svg,noscript,template,[hidden],[aria-hidden="true"],[role=navigation],.ad,.ads,.advertisement,.related,.comments,.sidebar,[style*="display:none" i],[style*="display: none" i]'
    ):
        tag.decompose()
    root = (
        soup.find("article")
        or soup.find("main")
        or soup.select_one('[role="main"]')
        or soup.body
        or soup
    )
    parts = [
        el.get_text(" ", strip=True)
        for el in root.find_all(
            ["h2", "h3", "h4", "p", "li", "pre", "blockquote", "dd", "dt", "tr"]
        )
        if not el.find_parent(["li", "blockquote", "tr", "pre"])
    ]
    text = "\n\n".join(t for t in parts if t).replace("\x00", "").strip()
    if re.search(
        r"(subscribe|sign in|log in) to (?:continue|read|unlock)", text, re.IGNORECASE
    ):
        raise ImportProblem("This article requires access. Choose a public article.")
    if len(text) < 100:
        raise ImportProblem(
            "No readable article found. The page may require JavaScript or sign-in."
        )
    return title, info, [(None, text)]
