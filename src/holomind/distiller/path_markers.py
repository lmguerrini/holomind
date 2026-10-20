"""A guard that detects a filesystem-looking path anywhere in a string."""

from __future__ import annotations

import re

_HOME_OR_DRIVE_PATTERN = re.compile(
    r"(?:/Users/|/home/|/private/|/Volumes/|~/|(?<!\w)file:|(?<![A-Za-z0-9])[A-Za-z]:[\\/](?!/))",
    re.IGNORECASE,
)
# A rooted path with two or more segments, wherever it sits inside a longer string -- not only at the
# very start, and not only behind a recognised home-directory prefix. A slash used as a word separator
# ("and/or", "2/3") never precedes a root, so it stays legal; a rooted two-segment path embedded after
# punctuation does. The preceding character is never itself a slash, so a URL's own "//" is not mistaken
# for the root of a path -- a scheme's second slash sits right after the first, not after a word character
# or the string start, so it never anchors a match here.
_ROOTED_PATH_PATTERN = re.compile(r"(?:^|[^\w/])/(?:[\w.\-]+/)+[\w.\-]*")
# A single-segment rooted path ("/etc", even a one-character "/a"), the same shape without a second
# segment: still preceded by the start of the string or a non-word, non-slash character, and never
# followed by another path or word character, so a slash used as a word separator or the second slash of
# a URL's "//" is not mistaken for one -- the string simply ends, or continues with punctuation, right
# after the lone segment.
_SINGLE_SEGMENT_ROOTED_PATTERN = re.compile(r"(?:^|[^\w/])/[\w.\-]+(?![\w.\-/])")
# A Windows UNC network path: two leading backslashes, a host, then a share.
_UNC_PATH_PATTERN = re.compile(r"\\\\[\w.\-]+\\[\w.\-]+")


def contains_path_marker(text: str) -> bool:
    """Detect a filesystem-looking path anywhere in ``text``, not only a leading one."""
    return bool(
        _HOME_OR_DRIVE_PATTERN.search(text)
        or _ROOTED_PATH_PATTERN.search(text)
        or _SINGLE_SEGMENT_ROOTED_PATTERN.search(text)
        or _UNC_PATH_PATTERN.search(text)
    )
