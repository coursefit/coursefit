"""Base model and shared text types for every U0 contract.

BR-GEN-1: frozen models; collections are tuples.
BR-GEN-2: ``extra="forbid"`` on every model.
BR-GEN-3: every string has a maximum length (see the text aliases below).
BR-GEN-4: control characters other than newline and tab are rejected.
"""

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def reject_control_chars(value: str) -> str:
    """Reject control characters other than newline and tab (BR-GEN-4)."""
    if _CONTROL_CHARS.search(value):
        raise ValueError("control characters are not allowed")
    return value


class ContractModel(BaseModel):
    """Base for every U0 model: frozen, unknown fields rejected (BR-GEN-1, BR-GEN-2)."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_default=True,
        allow_inf_nan=False,
    )


# Text aliases. Each carries an explicit maximum length (SECURITY-05).
ShortText = Annotated[
    str, StringConstraints(min_length=1, max_length=200), AfterValidator(reject_control_chars)
]
LineText = Annotated[
    str, StringConstraints(min_length=1, max_length=300), AfterValidator(reject_control_chars)
]
NoteText = Annotated[
    str, StringConstraints(min_length=1, max_length=500), AfterValidator(reject_control_chars)
]
ExplanationText = Annotated[
    str, StringConstraints(min_length=1, max_length=1000), AfterValidator(reject_control_chars)
]
LongText = Annotated[
    str, StringConstraints(min_length=1, max_length=2000), AfterValidator(reject_control_chars)
]
DescriptionText = Annotated[
    str, StringConstraints(max_length=5000), AfterValidator(reject_control_chars)
]
