"""CourseFit U2 C5 Roster Data: the SP27 Class Roster snapshot (``coursefit_cornell.roster``).

Maps the public Class Roster API into U0 ``Course`` models (``map_class``, recorded in
``aidlc-docs/construction/u2-cornell/c5-roster/functional-design/field-mapping.md``), keeps a
Postgres snapshot that swaps atomically, and serves reads from a per-instance cache.
Requests never call Cornell; only ``RosterRefresher`` (U6 job, U7 CLI) does.
"""

from coursefit_cornell.roster.client import (
    BASE_URL,
    USER_AGENT,
    RateLimiter,
    RosterClient,
    RosterRequestError,
)
from coursefit_cornell.roster.mapping import (
    FIELD_MAP_VERSION,
    SP27_FIELD_MAP,
    FieldMap,
    MappingError,
    SkipReason,
    clean_text,
    format_pattern,
    format_time,
    map_class,
    parse_pattern,
    parse_time,
)
from coursefit_cornell.roster.postgres import SWAP_TIMEOUTS, PostgresRosterRepository
from coursefit_cornell.roster.raw import RawClass, parse_raw_class
from coursefit_cornell.roster.refresher import (
    AdvisoryLock,
    NullLock,
    RefreshOutcome,
    RefreshReport,
    RosterRefresher,
)
from coursefit_cornell.roster.repository import (
    CourseIndex,
    InMemoryRosterRepository,
    RosterRepository,
    SnapshotInfo,
    listing_key,
    listing_keys,
)

__all__ = [
    "BASE_URL",
    "FIELD_MAP_VERSION",
    "SP27_FIELD_MAP",
    "SWAP_TIMEOUTS",
    "USER_AGENT",
    "AdvisoryLock",
    "CourseIndex",
    "FieldMap",
    "InMemoryRosterRepository",
    "MappingError",
    "NullLock",
    "PostgresRosterRepository",
    "RateLimiter",
    "RawClass",
    "RefreshOutcome",
    "RefreshReport",
    "RosterClient",
    "RosterRefresher",
    "RosterRepository",
    "RosterRequestError",
    "SkipReason",
    "SnapshotInfo",
    "clean_text",
    "format_pattern",
    "format_time",
    "listing_key",
    "listing_keys",
    "map_class",
    "parse_pattern",
    "parse_raw_class",
    "parse_time",
]
