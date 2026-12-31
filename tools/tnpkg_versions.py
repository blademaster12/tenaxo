#!/usr/bin/env python3
"""Version ranges for tnpkg: parse semver versions and match them against a range.

A version is `MAJOR.MINOR.PATCH` with optional pre-release and build metadata
(https://semver.org).  A tag of a git repository is a version when it is the
version itself or the version with a `v` in front (`v1.2.3`).

A range is a list of comparators separated by spaces; every comparator must
match (they are ANDed, like in Cargo or npm):

    `*`             any version
    `1.2.3`         exactly that version
    `=1.2.3`        exactly that version
    `>1.2.3`        greater than
    `>=1.2.3`       greater than or equal
    `<1.2.3`        smaller than
    `<=1.2.3`       smaller than or equal
    `^1.2.3`        compatible with: >=1.2.3 and <2.0.0
    `^0.2.3`        >=0.2.3 and <0.3.0  (0.x versions are not compatible)
    `^0.0.3`        >=0.0.3 and <0.0.4
    `~1.2.3`        >=1.2.3 and <1.3.0
    `~1.2`          >=1.2.0 and <1.3.0
    `~1`            >=1.0.0 and <2.0.0

A version with a pre-release (`1.2.3-beta.1`) only matches a comparator that
itself has a pre-release with the same `MAJOR.MINOR.PATCH`, as in Cargo: a
pre-release is not selected by `^1.2.3`.

This module only uses the Python standard library and never touches the
network or the file system.
"""

from __future__ import annotations

import re

__all__ = [
    "Version",
    "parse_version",
    "parse_range",
    "matches",
    "best_match",
    "InvalidVersion",
    "InvalidRange",
]


class InvalidVersion(ValueError):
    """A version that does not follow semver."""


class InvalidRange(ValueError):
    """A range that cannot be understood."""


# --- versions -----------------------------------------------------------------

_VERSION_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)"
    r"\.(?P<minor>0|[1-9]\d*)"
    r"\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<pre>[0-9A-Za-z.-]+))?"
    r"(?:\+(?P<build>[0-9A-Za-z.-]+))?\Z"
)


def _pre_key(pre: tuple) -> tuple:
    """Order key of a pre-release: numeric ids first (as numbers), then the rest."""
    out = []
    for ident in pre:
        if ident.isdigit():
            out.append((0, int(ident), ""))
        else:
            out.append((1, 0, ident))
    return tuple(out)


class Version:
    """A semantic version: major, minor, patch, pre-release and build metadata.

    Two versions are compared by major, minor and patch, then by the
    pre-release: a version without pre-release is GREATER than one with it
    (1.2.3 > 1.2.3-alpha).  A pre-release is compared identifier by
    identifier; numeric identifiers compare as numbers and are smaller than
    alphanumeric ones.  The build metadata is NOT part of the comparison.
    """

    __slots__ = ("major", "minor", "patch", "pre", "build", "text")

    def __init__(self, major: int, minor: int, patch: int, pre: tuple = (), build: str = "",
                 text: str = ""):
        self.major = major
        self.minor = minor
        self.patch = patch
        self.pre = tuple(pre)
        self.build = build
        self.text = text or f"{major}.{minor}.{patch}"

    def __repr__(self) -> str:  # pragma: no cover - only for debugging
        return f"Version({self.text!r})"

    def __str__(self) -> str:
        s = f"{self.major}.{self.minor}.{self.patch}"
        if self.pre:
            s += "-" + ".".join(self.pre)
        if self.build:
            s += "+" + self.build
        return s

    def core(self) -> tuple:
        """The (major, minor, patch) tuple, without pre-release nor build."""
        return (self.major, self.minor, self.patch)

    def key(self) -> tuple:
        """A tuple that orders versions: core, then 1/0 for pre-release, then the pre ids."""
        if not self.pre:
            return (self.major, self.minor, self.patch, 1, ())
        return (self.major, self.minor, self.patch, 0, _pre_key(self.pre))

    def __eq__(self, other) -> bool:
        return isinstance(other, Version) and self.key() == other.key()

    def __lt__(self, other) -> bool:
        return self.key() < other.key()

    def __le__(self, other) -> bool:
        return self.key() <= other.key()

    def __gt__(self, other) -> bool:
        return self.key() > other.key()

    def __ge__(self, other) -> bool:
        return self.key() >= other.key()

    def __hash__(self) -> int:
        return hash(self.key())


def _split_pre(pre: str) -> tuple:
    """Split a pre-release string into its identifiers."""
    return tuple(pre.split("."))


def parse_version(text: str) -> Version:
    """Parse `MAJOR.MINOR.PATCH[-pre][+build]`; raises InvalidVersion."""
    if not isinstance(text, str):
        raise InvalidVersion(f"invalid version: {text!r}")
    raw = text.strip()
    m = _VERSION_RE.match(raw)
    if not m:
        raise InvalidVersion(f"invalid version: {text!r}")
    return Version(
        int(m.group("major")),
        int(m.group("minor")),
        int(m.group("patch")),
        _split_pre(m.group("pre")) if m.group("pre") else (),
        m.group("build") or "",
        raw,
    )


def _cmp(a: Version, b: Version) -> int:
    """Compare two versions: -1, 0 or 1."""
    ka, kb = a.key(), b.key()
    if ka == kb:
        return 0
    return -1 if ka < kb else 1


# --- ranges -------------------------------------------------------------------

# A comparator is (op, version); op is one of =, >, >=, <, <=.
# The longest operators come first: ">=" must not be read as ">".
_OPS = (">=", "<=", "=", ">", "<")


class _Comparator:
    """One comparator of a range: an operator and a version."""

    __slots__ = ("op", "version")

    def __init__(self, op: str, version: Version):
        self.op = op
        self.version = version

    def matches(self, v: Version) -> bool:
        c = _cmp(v, self.version)
        if self.op == "=":
            return c == 0
        if self.op == ">":
            return c > 0
        if self.op == ">=":
            return c >= 0
        if self.op == "<":
            return c < 0
        return c <= 0

    def __repr__(self) -> str:  # pragma: no cover - only for debugging
        return f"_Comparator({self.op!r}, {self.version.text!r})"


class Range:
    """A range: the comparators that a version must satisfy all at once.

    An empty range (the `*` wildcard) matches every version without a
    pre-release.
    """

    __slots__ = ("comparators", "text", "any")

    def __init__(self, comparators, text: str, any_: bool = False):
        self.comparators = list(comparators)
        self.text = text
        self.any = any_

    def matches(self, v: Version) -> bool:
        if self.any:
            return not v.pre
        # A pre-release version only matches when some comparator mentions the
        # same core version with a pre-release (like Cargo).
        if v.pre:
            allowed = any(
                c.version.pre and c.version.core() == v.core() for c in self.comparators
            )
            if not allowed:
                return False
        return all(c.matches(v) for c in self.comparators)

    def __repr__(self) -> str:  # pragma: no cover - only for debugging
        return f"Range({self.text!r})"


def _caret_bounds(v: Version):
    """The >= and < bounds of a caret range (^1.2.3)."""
    lower = _Comparator(">=", v)
    if v.major > 0:
        upper = Version(v.major + 1, 0, 0)
    elif v.minor > 0:
        upper = Version(0, v.minor + 1, 0)
    else:
        upper = Version(0, 0, v.patch + 1)
    return lower, _Comparator("<", upper)


def _tilde_bounds(v: Version, parts: int):
    """The >= and < bounds of a tilde range (~1.2.3, ~1.2 or ~1).

    `~1.2.3` allows patch changes, `~1.2` allows minor changes and `~1`
    allows major changes (the same as Cargo).
    """
    lower = _Comparator(">=", v)
    if parts >= 3:
        upper = Version(v.major, v.minor + 1, 0)
    elif parts == 2:
        upper = Version(v.major, v.minor + 1, 0)
    else:
        upper = Version(v.major + 1, 0, 0)
    return lower, _Comparator("<", upper)


def _parse_comparator(text: str):
    """Parse one comparator; returns (comparators, parts)."""
    text = text.strip()
    if not text:
        raise InvalidRange("empty version range")
    if text.startswith("^"):
        body = text[1:].strip()
        if not body:
            raise InvalidRange("invalid version range")
        try:
            v = parse_version(_pad_version(body))
        except InvalidVersion as exc:
            raise InvalidRange("invalid version range") from exc
        lower, upper = _caret_bounds(v)
        return [lower, upper], 3
    if text.startswith("~"):
        body = text[1:].strip()
        if not body:
            raise InvalidRange("invalid version range")
        parts = body.count(".") + 1
        try:
            v = parse_version(_pad_version(body))
        except InvalidVersion as exc:
            raise InvalidRange("invalid version range") from exc
        lower, upper = _tilde_bounds(v, parts)
        return [lower, upper], parts
    for op in _OPS:
        if text.startswith(op):
            body = text[len(op):].strip()
            if not body:
                raise InvalidRange("invalid version range")
            try:
                v = parse_version(_pad_version(body))
            except InvalidVersion as exc:
                raise InvalidRange("invalid version range") from exc
            return [_Comparator(op, v)], 3
    try:
        v = parse_version(_pad_version(text))
    except InvalidVersion as exc:
        raise InvalidRange("invalid version range") from exc
    return [_Comparator("=", v)], 3


def _pad_version(text: str) -> str:
    """Add the missing .MINOR and .PATCH of a partial version (1 -> 1.0.0)."""
    if not text:
        raise InvalidRange("empty version range")
    base = text
    # A pre-release or build suffix belongs to the last part.
    suffix = ""
    for mark in ("-", "+"):
        idx = base.find(mark)
        if idx >= 0:
            suffix = base[idx:]
            base = base[:idx]
            break
    parts = base.split(".")
    if len(parts) > 3:
        raise InvalidRange("invalid version range")
    while len(parts) < 3:
        parts.append("0")
    return ".".join(parts) + suffix


def parse_range(text: str) -> Range:
    """Parse a range; raises InvalidRange."""
    if not isinstance(text, str):
        raise InvalidRange("invalid version range")
    raw = text.strip()
    if not raw:
        raise InvalidRange("empty version range")
    if raw == "*":
        return Range([], raw, any_=True)
    comparators = []
    for piece in raw.split():
        if piece == "*":
            # `1.*` or `*` inside a list: `1.*` means >=1.0.0 <2.0.0.
            if comparators:
                raise InvalidRange("invalid version range")
            raise InvalidRange("invalid version range")
        comps, _ = _parse_comparator(piece)
        comparators.extend(comps)
    if not comparators:
        raise InvalidRange("invalid version range")
    return Range(comparators, raw)


def matches(version: Version, rng: Range) -> bool:
    """True when `version` satisfies `rng`."""
    return rng.matches(version)


def best_match(versions, rng: Range):
    """The highest version of `versions` that satisfies `rng`, or None."""
    best = None
    for v in versions:
        if rng.matches(v) and (best is None or _cmp(v, best) > 0):
            best = v
    return best
