"""Inline citations: the answer text carries [F1], [P2]... right after what each source backs.

The model also lists the ids it used. The text and the list are reconciled here, so the
interface can turn every marker into a link to a real source:
- a marker for an id that was never given to the model is removed from the text;
- a valid id cited only in the text joins the list (the reader sees it, so it must resolve);
- "[F1, P2]" is split into "[F1][P2]".
"""

import re

# One bracket with one or more id-like tokens: [F1], [F1, P2], [M1; X3]. Tokens that
# aren't a source given to the model (X3) are dropped like invented ids.
_GROUP = re.compile(r"\s?\[((?:[A-Z]\d+)(?:\s*[,;]\s*[A-Z]\d+)*)\]")
_ID = re.compile(r"[A-Z]\d+")


def inline_ids(text: str) -> list[str]:
    """Ids cited in the text, in order of first appearance."""
    return list(dict.fromkeys(i for group in _GROUP.findall(text) for i in _ID.findall(group)))


def reconcile(text: str, listed: list[str], valid: set[str]) -> tuple[str, list[str]]:
    """Returns the text with only valid markers and the ids the answer cites."""

    def keep(match: re.Match[str]) -> str:
        ids = [i for i in _ID.findall(match.group(1)) if i in valid]
        if not ids:
            return ""
        return " " + "".join(f"[{i}]" for i in ids)

    clean = _GROUP.sub(keep, text)
    cited = [i for i in dict.fromkeys([*listed, *inline_ids(text)]) if i in valid]
    return clean.strip(), cited
