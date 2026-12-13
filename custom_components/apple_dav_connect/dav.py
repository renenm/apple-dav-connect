"""Read-only WebDAV transport and collection discovery for CardDAV and CalDAV."""

from __future__ import annotations

import asyncio
import re
from base64 import b64encode
from dataclasses import dataclass
from hashlib import sha256
from typing import Literal
from xml.etree import ElementTree as ET

from aiohttp import ClientError, ClientSession, ClientTimeout
from yarl import URL

Protocol = Literal["carddav", "caldav"]
DAV = "{DAV:}"
CARD = "{urn:ietf:params:xml:ns:carddav}"
CAL = "{urn:ietf:params:xml:ns:caldav}"
APPLE_HOSTS = {
    "carddav": re.compile(r"(?:p\d+-)?(?:contacts|carddav)\.icloud\.com"),
    "caldav": re.compile(r"(?:p\d+-)?caldav\.icloud\.com"),
}
XML_NS = 'xmlns:d="DAV:" xmlns:a="urn:ietf:params:xml:ns:carddav" xmlns:c="urn:ietf:params:xml:ns:caldav"'
MAX_RESPONSE_BYTES = 16 * 1024 * 1024
SERVER_TIMEOUT = ClientTimeout(total=25)
REDIRECT_STATUSES = {301, 302, 307, 308}


class DavError(Exception):
    """Expose an error category without a URL, credentials or response body."""

    def __init__(self, code: str = "cannot_connect") -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Collection:
    """A discovered address book or calendar collection."""

    url: str
    name: str
    protocol: Protocol
    components: tuple[str, ...] | None = None
    color: str | None = None

    @property
    def key(self) -> str:
        # Keep IDs stable across name changes and iCloud shard migrations.
        path = URL(self.url).raw_path.rstrip("/")
        return sha256(f"{self.protocol}:{path}".encode()).hexdigest()[:24]

    def accepts(self, component: str) -> bool:
        return self.protocol == "caldav" and (
            self.components is None or component in self.components
        )


def propfind(properties: str) -> str:
    """Build a DAV PROPFIND body from constant property tags."""
    return f"<d:propfind {XML_NS}><d:prop>{properties}</d:prop></d:propfind>"


def https_url(value: str, base: URL | None = None) -> URL:
    """Validate a URL before it can receive credentials."""
    try:
        url = URL(value.strip())
        if base is not None:
            url = base.join(url)
        if (
            url.scheme != "https"
            or not url.raw_host
            or not url.port
            or url.user is not None
            or url.password is not None
            or url.query_string
            or url.fragment
        ):
            raise DavError("invalid_url")
    except (ValueError, UnicodeError):
        raise DavError("invalid_url") from None
    return url


def multistatus(payload: bytes | bytearray) -> list[tuple[str, ET.Element]]:
    """Extract successful properties. A failed resource is never an empty result."""
    try:
        text = payload.decode("utf-8-sig")
        if "<!DOCTYPE" in text or "\x00" in text:
            raise DavError("invalid_response")
        root = ET.fromstring(text)
    except (ET.ParseError, UnicodeError):
        raise DavError("invalid_response") from None
    if root.tag != DAV + "multistatus":
        raise DavError("invalid_response")

    rows = []
    for response in root.findall(DAV + "response"):
        href = response.findtext(DAV + "href")
        status = response.findtext(DAV + "status")
        if not href or (status and not _success(status)):
            raise DavError("invalid_response")
        props = ET.Element("properties")
        for group in response.findall(DAV + "propstat"):
            if _success(group.findtext(DAV + "status", "")):
                props.extend(group.findall(DAV + "prop/*"))
        rows.append((href, props))
    return rows


def _success(status: str) -> bool:
    return bool(re.match(r"HTTP/\S+\s+2\d\d\b", status))


class DavClient:
    """Restrict the client to HTTPS PROPFIND and REPORT calls."""

    def __init__(
        self,
        session: ClientSession,
        url: str,
        username: str,
        password: str,
        protocol: Protocol,
    ) -> None:
        self.session = session
        self.root = https_url(url)
        self.protocol = protocol
        self._requests = asyncio.Semaphore(4)
        username = username.strip()
        if not username or ":" in username or not password:
            raise DavError("invalid_auth")
        credentials = f"{username}:{password}".encode()
        self._authorization = "Basic " + b64encode(credentials).decode("ascii")

    def resolve(self, base: URL, href: str) -> URL:
        """Always restrict redirects and discovered hrefs to trusted origins."""
        url = https_url(href, base)
        if self.root.origin() == url.origin():
            return url
        apple = APPLE_HOSTS[self.protocol]
        if all(
            item.port == 443 and apple.fullmatch(item.raw_host)
            for item in (self.root, url)
        ):
            return url
        raise DavError("unsafe_redirect")

    async def request(
        self, url: str | URL, body: str, *, depth: int = 0, report: bool = False
    ) -> tuple[URL, list[tuple[str, ET.Element]]]:
        target = self.resolve(self.root, str(url))
        headers = {
            "Authorization": self._authorization,
            "Content-Type": "application/xml; charset=utf-8",
            "Depth": str(depth),
        }
        try:
            async with self._requests:
                for _ in range(5):
                    async with self.session.request(
                        "REPORT" if report else "PROPFIND",
                        target,
                        headers=headers,
                        data=body.encode(),
                        allow_redirects=False,
                        timeout=SERVER_TIMEOUT,
                    ) as response:
                        location = response.headers.get("Location")
                        if response.status in REDIRECT_STATUSES and location:
                            target = self.resolve(target, location)
                            continue
                        if response.status in (401, 403):
                            raise DavError("invalid_auth")
                        if response.status in (404, 405):
                            raise DavError("not_found")
                        if response.status == 413:
                            raise DavError("response_too_large")
                        if response.status != 207:
                            raise DavError()
                        payload = bytearray()
                        async for chunk in response.content.iter_chunked(65536):
                            payload.extend(chunk)
                            if len(payload) > MAX_RESPONSE_BYTES:
                                raise DavError("response_too_large")
                        return target, await asyncio.to_thread(multistatus, payload)
        except (ClientError, OSError, TimeoutError):
            raise DavError() from None
        raise DavError("unsafe_redirect")

    async def discover(self) -> list[Collection]:
        """Accept a root URL, a principal URL, or a direct collection URL."""
        try:
            return await self._discover(self.root)
        except DavError as err:
            if self.root.path != "/" or err.code not in {"not_found", "no_collections"}:
                raise
            return await self._discover(self.root / ".well-known" / self.protocol)

    async def _discover(self, url: URL) -> list[Collection]:
        prefix, resource_type, home_property = (
            ("a", CARD + "addressbook", "addressbook-home-set")
            if self.protocol == "carddav"
            else ("c", CAL + "calendar", "calendar-home-set")
        )
        namespace = CARD if prefix == "a" else CAL
        properties = propfind(
            "<d:resourcetype/><d:displayname/><d:current-user-principal/>"
            f"<{prefix}:{home_property}/><c:supported-calendar-component-set/>"
            '<i:calendar-color xmlns:i="http://apple.com/ns/ical/"/>'
        )
        base, rows = await self.request(url, properties)
        if not rows:
            raise DavError("no_collections")
        href, props = rows[0]
        if props.find(DAV + "resourcetype/" + resource_type) is not None:
            return [self._collection(base, href, props)]
        home_path = namespace + home_property + "/" + DAV + "href"
        homes = [item.text for item in props.findall(home_path) if item.text]
        principal = props.findtext(DAV + "current-user-principal/" + DAV + "href")
        if not homes and principal:
            base, rows = await self.request(self.resolve(base, principal), properties)
            homes = [
                item.text
                for _, row in rows
                for item in row.findall(home_path)
                if item.text
            ]

        collections: dict[str, Collection] = {}
        for home in homes:
            collection_base, rows = await self.request(
                self.resolve(base, home), properties, depth=1
            )
            for href, props in rows:
                if props.find(DAV + "resourcetype/" + resource_type) is not None:
                    item = self._collection(collection_base, href, props)
                    collections[item.key] = item
        if not collections:
            raise DavError("no_collections")
        return sorted(collections.values(), key=lambda item: item.name.casefold())

    def _collection(self, base: URL, href: str, props: ET.Element) -> Collection:
        supported = props.find(CAL + "supported-calendar-component-set")
        components = None
        if supported is not None:
            components = tuple(
                comp.attrib["name"].upper()
                for comp in supported.findall(CAL + "comp")
                if "name" in comp.attrib
            )
        color = props.findtext("{http://apple.com/ns/ical/}calendar-color", "")
        return Collection(
            str(self.resolve(base, href)),
            props.findtext(DAV + "displayname") or self.protocol.capitalize(),
            self.protocol,
            components,
            color[:7]
            if re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", color)
            else None,
        )
