"""The ``roster inspect-fields`` drift check (FD domain-entities §4; BR-U7-RS-2, RS-3; FR-7.5).

Compares live roster objects with the recorded SP27 mapping
(``aidlc-docs/construction/u2-cornell/c5-roster/functional-design/field-mapping.md``):

- **missing**: a key C5 reads (a field of its ``Raw*`` models) is absent from an object.
  ``null``, ``""`` and ``[]`` count as present: the roster sends empty values that way.
- **new**: a key that C5 neither reads nor lists as ignored. Information only.

Only key names (public API field names) and counts are reported, never values.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from pydantic import BaseModel

from coursefit_cornell.roster.raw import RawClass, RawCombination, RawGroup, RawMeeting, RawSection

Level = str  # "class", "enrollGroup", "section", "meeting", "combination"


def _read(model: type[BaseModel]) -> frozenset[str]:
    return frozenset(model.model_fields)


@dataclass(frozen=True)
class LevelKeys:
    read: frozenset[str]
    ignored: frozenset[str] = frozenset()
    ignored_prefixes: tuple[str, ...] = ()

    def is_known(self, key: str) -> bool:
        return key in self.read or key in self.ignored or key.startswith(self.ignored_prefixes)


RECORDED_KEYS: Final[Mapping[Level, LevelKeys]] = {
    "class": LevelKeys(
        read=_read(RawClass),
        ignored=frozenset(
            {
                "strm",
                "crseAttrs",
                "crseAttrValueGroups",
                "acadCareer",
                "acadGroup",
                "lastTermsOffered",
                "exploreCriteriaIds",
            }
        ),
        ignored_prefixes=(
            "catalog",
        ),  # catalogFee, catalogOutcomes, the always-null catalog fields
    ),
    "enrollGroup": LevelKeys(
        read=_read(RawGroup),
        ignored=frozenset({"sessionBeginDt", "sessionEndDt", "sessionLong", "exploreCriteriaIds"}),
        ignored_prefixes=("gradingBasis",),
    ),
    "section": LevelKeys(
        read=_read(RawSection),
        ignored=frozenset(
            {
                "ssrComponentLong",
                "isComponentGraded",
                "openStatus",
                "topicDescription",
                "notes",
                "crseAttrs",
                "materials",
                # In the SP27 fixtures but not named in field-mapping.md (U7 Step 8; raised with
                # Aryan for the mapping doc). C5 doesn't read them.
                "exploreCriteriaIds",
                "instrModeDescrshort",
            }
        ),
        ignored_prefixes=("campus", "location", "addConsent"),
    ),
    "meeting": LevelKeys(
        read=_read(RawMeeting),
        ignored=frozenset({"classMtgNbr", "instructors", "meetingTopicDescription"}),
    ),
    "combination": LevelKeys(read=_read(RawCombination), ignored=frozenset({"type"})),
}
"""The recorded SP27 key set per level (FD domain-entities §4, ``RecordedKeys``)."""

_CHILDREN: Final[Mapping[Level, tuple[tuple[str, Level], ...]]] = {
    "class": (("enrollGroups", "enrollGroup"),),
    "enrollGroup": (("classSections", "section"), ("simpleCombinations", "combination")),
    "section": (("meetings", "meeting"),),
}


@dataclass
class KeyDrift:
    missing: Counter[str] = field(default_factory=Counter)  # "level.key" -> objects missing it
    new: Counter[str] = field(default_factory=Counter)  # "level.key" -> objects carrying it

    def add(self, other: "KeyDrift") -> None:
        self.missing.update(other.missing)
        self.new.update(other.new)


def key_drift(obj: Mapping[str, Any], level: Level = "class") -> KeyDrift:
    """Walk one raw class object (and its nested objects) against ``RECORDED_KEYS``."""
    drift = KeyDrift()
    _walk(obj, level, drift)
    return drift


def _walk(obj: object, level: Level, drift: KeyDrift) -> None:
    if not isinstance(obj, Mapping):
        return
    known = RECORDED_KEYS[level]
    keys = {key for key in obj if isinstance(key, str)}
    for key in sorted(known.read - keys):
        drift.missing[f"{level}.{key}"] += 1
    for key in sorted(k for k in keys if not known.is_known(k)):
        drift.new[f"{level}.{key}"] += 1
    for child_key, child_level in _CHILDREN.get(level, ()):
        children = obj.get(child_key)
        if isinstance(children, list):
            for child in children:
                _walk(child, child_level, drift)


def combine(drifts: Iterable[KeyDrift]) -> KeyDrift:
    total = KeyDrift()
    for drift in drifts:
        total.add(drift)
    return total
