"""Failed-login throttling per source address (BR-AF-1 to BR-AF-5; FD Q7, C1).

The stored ``ip_hash`` is a plain SHA-256, which can be reversed for IPv4 by hashing every
address. **Short retention is the privacy control, not the hash** (BR-AF-4): every write
also deletes rows from ended windows, so the table holds at most the current 5-minute
window. The block check is a plain read and so a soft threshold: a burst of concurrent
requests can get a few failures past 20 before the block applies (BR-AF-3).
"""

import hashlib
import ipaddress
from typing import Final

from coursefit_platform.db.database import Database

THRESHOLD: Final = 20


def normalize_address(source_ip: str) -> str | None:
    """IPv4 as is; IPv6 reduced to its /64 prefix; IPv4-mapped IPv6 as IPv4 (BR-AF-2)."""
    try:
        address = ipaddress.ip_address(source_ip.strip())
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.IPv6Network((address, 64), strict=False))
    return str(address)


def address_key(source_ip: str | None) -> bytes | None:
    """The counter key for a source address, or ``None`` when there is no usable address."""
    if not source_ip:
        return None
    normalized = normalize_address(source_ip)
    if normalized is None:
        return None
    return hashlib.sha256(normalized.encode("ascii")).digest()


async def is_blocked(db: Database, key: bytes) -> bool:
    row = await db.fetch_one(
        "SELECT count FROM auth_failure_counters WHERE ip_hash = %s "
        "AND window_start = date_bin('5 minutes', now(), TIMESTAMPTZ '2000-01-01 00:00:00+00')",
        [key],
    )
    return row is not None and int(row["count"]) >= THRESHOLD


async def record_failure(db: Database, key: bytes) -> None:
    """One insert-or-increment, plus deletion of ended windows, in one transaction."""
    async with db.transaction():
        await db.execute(
            "DELETE FROM auth_failure_counters "
            "WHERE window_start < date_bin('5 minutes', now(), TIMESTAMPTZ '2000-01-01 00:00:00+00')"
        )
        await db.execute(
            "INSERT INTO auth_failure_counters (ip_hash, window_start, count) "
            "VALUES (%s, date_bin('5 minutes', now(), TIMESTAMPTZ '2000-01-01 00:00:00+00'), 1) "
            "ON CONFLICT (ip_hash, window_start) "
            "DO UPDATE SET count = auth_failure_counters.count + 1",
            [key],
        )
