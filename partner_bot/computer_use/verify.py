"""Postconditions and verification.

An action is not successful because the driver accepted it. It is successful when
the expected state can be read back from the new snapshot. If the tree is
truncated and the target is outside it, the honest answer is ``UNVERIFIED``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .models import ActionStatus, Snapshot, Verification

PostconditionKind = Literal[
    "element_value",
    "element_present",
    "element_absent",
    "window_title",
    "text_present",
]


@dataclass(frozen=True, slots=True)
class Postcondition:
    kind: PostconditionKind
    role: str | None = None
    name: str | None = None
    token: str | None = None
    expected: str | None = None
    contains: bool = False
    description: str = ""

    def describe(self) -> str:
        if self.description:
            return self.description
        target = self.token or f"{self.role or '*'}:{self.name or '*'}"
        if self.kind == "element_value":
            return f"{target}.value == {self.expected!r}"
        if self.kind == "element_present":
            return f"{target} present"
        if self.kind == "element_absent":
            return f"{target} absent"
        if self.kind == "window_title":
            return f"window title contains {self.expected!r}"
        return f"text present {self.expected!r}"

    def check(self, snapshot: Snapshot) -> Verification:
        element = self._find(snapshot)

        if self.kind == "element_value":
            if element is None:
                return _missing(snapshot, self)
            actual = element.value if element.value is not None else element.label
            if self._matches(actual):
                return Verification(
                    ActionStatus.VERIFIED,
                    f"{self.describe()} (actual={actual!r})",
                )
            return Verification(
                ActionStatus.FAILED,
                f"{self.describe()} (actual={actual!r})",
            )

        if self.kind == "element_present":
            if element is not None:
                return Verification(ActionStatus.VERIFIED, self.describe())
            return _missing(snapshot, self)

        if self.kind == "element_absent":
            if element is None:
                if snapshot.truncated:
                    return Verification(
                        ActionStatus.UNVERIFIED,
                        f"{self.describe()}: tree truncated, absence not proven",
                    )
                return Verification(ActionStatus.VERIFIED, self.describe())
            return Verification(ActionStatus.FAILED, f"{self.describe()}: still present")

        if self.kind == "window_title":
            expected = self.expected or ""
            if expected.lower() in snapshot.title.lower():
                return Verification(ActionStatus.VERIFIED, self.describe())
            return Verification(
                ActionStatus.FAILED,
                f"{self.describe()} (actual title={snapshot.title!r})",
            )

        if self.kind == "text_present":
            expected = (self.expected or "").lower()
            haystacks = [snapshot.title, *(e.label for e in snapshot.elements), *(e.value or "" for e in snapshot.elements)]
            if any(expected in h.lower() for h in haystacks if h):
                return Verification(ActionStatus.VERIFIED, self.describe())
            if snapshot.truncated:
                return Verification(
                    ActionStatus.UNVERIFIED,
                    f"{self.describe()}: tree truncated",
                )
            return Verification(ActionStatus.FAILED, f"{self.describe()}: not found")

        return Verification(ActionStatus.UNVERIFIED, f"unknown postcondition {self.kind!r}")

    def _find(self, snapshot: Snapshot):
        """Resolve the target across a post-action snapshot.

        Element tokens are per-snapshot, so a token captured before an action is
        expected to be invalid afterwards. The trailing numeric index is stable
        for the same window in cua-driver's element projection, so use it as a
        fallback before giving up. Role/name remain the preferred stable key.
        """

        if self.token:
            found = snapshot.find(token=self.token)
            if found is not None:
                return found
            if ":" in self.token:
                suffix = self.token.rsplit(":", 1)[1]
                if suffix.isdigit():
                    found = next(
                        (e for e in snapshot.elements if e.index == int(suffix)),
                        None,
                    )
                    if found is not None:
                        return found
        return snapshot.find(role=self.role, name=self.name)

    def _matches(self, actual: str | None) -> bool:
        if actual is None:
            return False
        if self.expected is None:
            return True
        if self.contains:
            return self.expected in actual
        return actual == self.expected


class Verifier:
    def verify(self, postcondition: Postcondition, snapshot: Snapshot) -> Verification:
        return postcondition.check(snapshot)

    def verify_all(
        self, postconditions: tuple[Postcondition, ...] | list[Postcondition], snapshot: Snapshot
    ) -> Verification:
        details: list[str] = []
        status = ActionStatus.VERIFIED
        for postcondition in postconditions:
            result = postcondition.check(snapshot)
            details.append(result.detail)
            if result.status is ActionStatus.FAILED:
                status = ActionStatus.FAILED
            elif result.status is ActionStatus.UNVERIFIED and status is ActionStatus.VERIFIED:
                status = ActionStatus.UNVERIFIED
        return Verification(status, "; ".join(d for d in details if d))


def _missing(snapshot: Snapshot, postcondition: Postcondition) -> Verification:
    detail = f"{postcondition.describe()}: target not found"
    if snapshot.truncated:
        return Verification(
            ActionStatus.UNVERIFIED,
            detail + " (tree truncated; re-observe with a narrower query)",
        )
    return Verification(ActionStatus.FAILED, detail)


# Common constructors keep call sites readable.

def value_is(*, role: str | None = None, name: str | None = None, token: str | None = None, expected: str, contains: bool = False) -> Postcondition:
    return Postcondition("element_value", role=role, name=name, token=token, expected=expected, contains=contains)


def present(*, role: str | None = None, name: str | None = None, token: str | None = None) -> Postcondition:
    return Postcondition("element_present", role=role, name=name, token=token)


def absent(*, role: str | None = None, name: str | None = None, token: str | None = None) -> Postcondition:
    return Postcondition("element_absent", role=role, name=name, token=token)


def title_contains(expected: str) -> Postcondition:
    return Postcondition("window_title", expected=expected)


def text_present(expected: str) -> Postcondition:
    return Postcondition("text_present", expected=expected)
