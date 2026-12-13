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
DATE_PATTERN = re.compile(
    r"(?:(?P<year>[0-9]{4})-?|--)(?P<month>[0-9]{2})-?(?P<day>[0-9]{2})(?:T.*)?"
)
APPLE_OMIT_YEAR = 1604
STRUCTURED_NAME = re.compile(r"((?:\\.|[^;\\])*)(?:;|$)")


@dataclass(frozen=True)
class Contact:
    """Names and birthday information retained only in memory."""

    key: str
    name: str
    given_name: str | None
    birthday: tuple[int, int] | None
    family_name: str | None = None
    birth_year: int | None = None

    def display_name(self, first_name_only: bool) -> str:
        if first_name_only:
            return self.given_name or self.name.split()[0]
        if self.given_name and self.family_name:
            return f"{self.given_name} {self.family_name}"
        return self.name

    def birthday_label(self, year: int, first_name_only: bool) -> str:
        """Format the name and the age reached on the birthday in this year."""
        name = self.display_name(first_name_only)
        if first_name_only or self.birth_year is None or self.birth_year > year:
            return name
        age = year - self.birth_year
        unit = "Jahr" if age == 1 else "Jahre"
        return f"{name} ({age} {unit})"


def parse_contact(key: str, card: str) -> Contact | None:
    """Unfold vCard lines and read FN, N and BDAY, including yearless dates."""
    fields = {}
    birthday_parameters = ""
    for line in re.sub(r"\r?\n[ \t]", "", card).splitlines():
        header, _, value = line.partition(":")
        field = header.partition(";")[0].split(".")[-1].upper()
        if field in {"FN", "N", "BDAY"}:
            fields[field] = value.strip()
            if field == "BDAY":
                birthday_parameters = header.partition(";")[2].upper()
    parts = STRUCTURED_NAME.findall(fields.get("N", "")) + ["", ""]
    family, given = (_text(part) for part in parts[:2])
    name = _text(fields.get("FN", "")) or " ".join(
        part for part in (given, family) if part
    )
    if not name:
        return None

    birthday, birth_year = _parse_birthday(fields.get("BDAY", ""), birthday_parameters)
    return Contact(
        key,
        name,
        given or None,
        birthday,
        family_name=family or None,
        birth_year=birth_year,
    )


def _parse_birthday(
    value: str, parameters: str
) -> tuple[tuple[int, int] | None, int | None]:
    match = DATE_PATTERN.fullmatch(value)
    if not match:
        return None, None
    month, day = int(match["month"]), int(match["day"])
    try:
        # Validate a recurring day without discarding February 29.
        date(2000, month, day)
    except ValueError:
        return None, None
    birthday = (month, day)
    year = int(match["year"] or 0)
    # Some imported Apple cards retain the placeholder after losing its parameter.
    if year in (0, APPLE_OMIT_YEAR) or any(
        item.partition("=")[0].strip() == "X-APPLE-OMIT-YEAR"
        for item in parameters.split(";")
    ):
        return birthday, None
    try:
        date(year, month, day)
    except ValueError:
        return birthday, None
    return birthday, year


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
