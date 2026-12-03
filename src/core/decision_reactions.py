"""Discover explicit go/no-go prompts for Discord's one-tap reactions.

This is presentation only. A bot's seed is never a user's decision, and the
existing reaction handlers still decide who may approve what. Do not infer a
request from emoji in a status report, quotation, or code example.
"""

import re

_ACTION = re.compile(
    r"^(?:(?:please|vänligen)\s+)?"
    r"(?:react|tap|click|reagera|tryck|klicka|markera|approve|godkänn)\b", re.I,
)
_GO_NO_GO = re.compile(r"^go\s*/\s*no[ -]?go\s*[:?]", re.I)
_PAIRS = (("✅", "🔴"), ("✅", "❌"), ("🟢", "🔴"))
_YES = r"(?:go|approve|yes|godkänn|ja)"
_NO = r"(?:no[ -]?go|reject|deny|stop|hold|no|avslå|nej)"

# "🔁 = repost it" — an emoji the author assigns a meaning to, rather than one
# of the known approve/reject pairs. A decision whose options are neither yes
# nor no still has to be one tap on a phone, and hunting an emoji in the picker
# to answer is exactly the work the seed exists to remove.
_ASSIGNED = re.compile(r"^(\S{1,4}?)\s*[=:]\s+(\S.*)$")
# The expand-shortcut is the bot's own control and must not also mean a choice.
_RESERVED = ("🔍", "📄")


# The reply contract's DECISION block lists its choices as "A - ..." lines.
# Approve/reject icons on a pick-one question read as yes/no and confused the
# owner, so lettered options get letter tiles instead: one per option, A first.
_LETTER_OPTION = re.compile(r"^([A-E])\s*[-–:.)]\s+\S")
_MAX_OPTIONS = 5
_LETTER_TILES = {c: chr(0x1F1E6 + i) for i, c in enumerate("ABCDE")}
_DECISION_HEADING = re.compile(r"^(?:decision|options)\b", re.I)


def _letter_options(lines: list[str]) -> tuple[str, ...]:
    """Tiles for an "A - / B - ..." run under a DECISION or OPTIONS heading."""
    if not any(_DECISION_HEADING.match(line) for line in lines):
        return ()
    runs = []
    for start, line in enumerate(lines):
        m = _LETTER_OPTION.match(line)
        if not m or m[1] != "A":
            continue
        letters = []
        for nxt in lines[start:]:
            m = _LETTER_OPTION.match(nxt)
            if not m or m[1] != "ABCDE"[len(letters)]:
                break
            letters.append(m[1])
        if len(letters) >= 2:
            runs.append(tuple(_LETTER_TILES[c] for c in letters))
    # Two separate option lists in one message are two questions: no controls.
    return runs[0] if len(runs) == 1 else ()


def _assigned_emoji(line: str) -> str:
    """The emoji a line assigns a meaning to, or "" if it does not."""
    match = _ASSIGNED.match(line)
    if not match:
        return ""
    token = match[1]
    if token in _RESERVED or any(c.isascii() or c.isalnum() for c in token):
        return ""
    return token


def decision_reactions(content: str) -> tuple[str, ...]:
    """Return the requested binary pair, or nothing for absent/ambiguous asks.

    Supported prompts are an imperative with an explicit pair, a paired
    approval/rejection legend, or a Go/no-go question/heading (defaults to
    ✅/🔴). Formal cards can keep their explicit ✅/❌ vocabulary.
    """
    if content.lstrip().startswith("📨"):
        return ()  # An inter-agent relay is not a new request to the reader.
    lines = []
    fence = None
    for line in content.splitlines():
        if line.startswith(("    ", "\t")) and fence is None:
            lines.append("")  # Markdown's indented code form.
            continue
        line = line.strip()
        marker = re.match(r"(`{3,}|~{3,})", line)
        if marker:
            run = marker[1]
            if fence is None:
                fence = run
            elif run[0] == fence[0] and len(run) >= len(fence):
                fence = None
            lines.append("")
            continue
        if fence or line.startswith(">") or line.startswith(('"', "“", "‘")):
            lines.append("")
            continue
        # Formatting is not content. Inline examples cannot create controls.
        line = re.sub(r"`+[^`]*`+", "", line)
        line = re.sub(r"^<@!?\d+>\s*", "", line)
        line = re.sub(r"^[#*\-\s]+", "", line).replace("**", "").replace("__", "")
        lines.append(line)

    lettered = _letter_options(lines)
    if lettered:
        return lettered

    matches = set()
    for index, line in enumerate(lines):
        pairs = [pair for pair in _PAIRS if all(emoji in line for emoji in pair)]
        if _ACTION.match(line) and len(pairs) == 1:
            matches.add(pairs[0])
        if _GO_NO_GO.match(line):
            # Do not invent a pair when the author supplied conflicting ones.
            if len(pairs) == 1:
                matches.add(pairs[0])
            elif not any(emoji in line for pair in _PAIRS for emoji in pair):
                matches.add(("✅", "🔴"))
        nxt = lines[index + 1] if index + 1 < len(lines) else ""
        # A run of option lines ("🅰️ = ...", "🅱️ = ...", "🔴 = ...") is one
        # legend. Reading it pairwise found two overlapping pairs in a
        # three-option decision, called it ambiguous and seeded nothing.
        prev = _assigned_emoji(lines[index - 1]) if index else ""
        if _assigned_emoji(line) and not prev:
            run = []
            for candidate in lines[index:index + _MAX_OPTIONS + 1]:
                emoji = _assigned_emoji(candidate)
                if not emoji:
                    break
                run.append(emoji)
            if 2 <= len(run) <= _MAX_OPTIONS and len(set(run)) == len(run):
                matches.add(tuple(run))
        legend = line + "\n" + nxt
        for yes, no in _PAIRS:
            if re.match(
                rf"^{yes}\s*[:=]?\s*{_YES}\b[^\n]*[\n/|·,;]\s*"
                rf"{no}\s*[:=]?\s*{_NO}\b", legend, re.I,
            ):
                matches.add((yes, no))
    return next(iter(matches)) if len(matches) == 1 else ()
