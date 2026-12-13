"""Read the names and birthdays needed by the contact and calendar entities."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from xml.sax.saxutils import escape

from yarl import URL

from .dav import CARD, DAV, XML_NS, Collection, DavClient, DavError, propfind

MEMBERS = propfind("<d:resourcetype/><d:getetag/>")
DATE_PATTERN = re.compile(r"(?:\d{4}-?|--)(\d{2})-?(\d{2})(?:T.*)?")
STRUCTURED_NAME = re.compile(r"((?:\\.|[^;\\])*)(?:;|$)")


@dataclass(frozen=True)
class Contact:
    """The subset retained in memory, omitting contact details and birth years."""

    key: str
    name: str
    given_name: str | None
    birthday: tuple[int, int] | None

    def display_name(self, first_name_only: bool) -> str:
        if first_name_only:
            return self.given_name or self.name.split()[0]
        return self.name


def parse_contact(key: str, card: str) -> Contact | None:
    """Unfold vCard lines and read FN, N and BDAY, including yearless dates."""
    fields = {}
    for line in re.sub(r"\r?\n[ \t]", "", card).splitlines():
        header, _, value = line.partition(":")
        field = header.partition(";")[0].split(".")[-1].upper()
        if field in {"FN", "N", "BDAY"}:
            fields[field] = value.strip()
    parts = STRUCTURED_NAME.findall(fields.get("N", "")) + ["", ""]
    family, given = (_text(part) for part in parts[:2])
    name = _text(fields.get("FN", "")) or " ".join(
        part for part in (given, family) if part
    )
    if not name:
        return None

    birthday = None
    if match := DATE_PATTERN.fullmatch(fields.get("BDAY", "")):
        month, day = map(int, match.groups())
        try:
            date(2000, month, day)
        except ValueError:
            pass
        else:
            birthday = (month, day)
    return Contact(key, name, given or None, birthday)


def _text(value: str) -> str:
    unescaped = re.sub(
        r"\\([\\,;nN])", lambda match: " " if match[1] in "nN" else match[1], value
    )
    return " ".join(unescaped.split())


class ContactReader:
    """Refresh new or changed cards by ETag and commit a complete in-memory snapshot."""

    def __init__(self, client: DavClient) -> None:
        self.client = client
        self.cache: dict[str, dict[str, tuple[str, Contact | None]]] = {}

    async def read(self, books: list[Collection]) -> tuple[Contact, ...]:
        cache = {}
        for book in books:
            cache[book.key] = await self._read_book(book)
        self.cache = cache
        return tuple(
            contact
            for book in cache.values()
            for _, contact in book.values()
            if contact
        )

    async def _read_book(
        self, book: Collection
    ) -> dict[str, tuple[str, Contact | None]]:
        base, rows = await self.client.request(book.url, MEMBERS, depth=1)
        versions = {}
        found_book = False
        for href, props in rows:
            path = self.client.resolve(base, href).raw_path
            if path.rstrip("/") == base.raw_path.rstrip("/"):
                found_book = True
                continue
            if props.find(DAV + "resourcetype/" + DAV + "collection") is not None:
                continue
            if len(props) == 0:
                raise DavError("invalid_response")
            versions[path] = props.findtext(DAV + "getetag") or ""
        if not found_book and not versions:
            raise DavError("invalid_response")

        previous = self.cache.get(book.key, {})
        updated = {}
        changed = []
        for path, version in versions.items():
            item = previous.get(path)
            if item and version and version == item[0]:
                updated[path] = item
            else:
                changed.append(path)
        for offset in range(0, len(changed), 20):
            batch = await self._fetch_cards(
                base, book.key, changed[offset : offset + 20]
            )
            updated.update(
                {path: (versions[path], item) for path, item in batch.items()}
            )
        return updated

    async def _fetch_cards(
        self, url: URL, key: str, paths: list[str]
    ) -> dict[str, Contact | None]:
        hrefs = "".join(f"<d:href>{escape(path)}</d:href>" for path in paths)
        body = (
            f"<a:addressbook-multiget {XML_NS}><d:prop><a:address-data>"
            '<a:prop name="FN"/><a:prop name="N"/><a:prop name="BDAY"/>'
            f"</a:address-data></d:prop>{hrefs}</a:addressbook-multiget>"
        )
        try:
            base, rows = await self.client.request(url, body, depth=1, report=True)
        except DavError as err:
            # Some servers return full cards, including large photos.
            if err.code != "response_too_large" or len(paths) < 2:
                raise
            midpoint = len(paths) // 2
            left = await self._fetch_cards(url, key, paths[:midpoint])
            right = await self._fetch_cards(url, key, paths[midpoint:])
            return left | right

        cards = {}
        for href, props in rows:
            path = self.client.resolve(base, href).raw_path
            card = props.findtext(CARD + "address-data")
            if not card or "BEGIN:VCARD" not in card or "END:VCARD" not in card:
                raise DavError("invalid_response")
            cards[path] = card
        if cards.keys() != set(paths):
            raise DavError("invalid_response")

        def parse() -> dict[str, Contact | None]:
            return {
                path: parse_contact(
                    sha256(f"{key}:{path}".encode()).hexdigest()[:24], card
                )
                for path, card in cards.items()
            }

        return await asyncio.to_thread(parse)
