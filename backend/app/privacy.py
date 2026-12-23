"""Strip secrets customers should never send in chat.

Runs on every customer message BEFORE it is stored or sent to the AI provider,
so card numbers, BVN/NIN and PINs/passwords never leave this server and never
appear in the chat history or logs.
"""

import re
from dataclasses import dataclass, field

_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_ELEVEN = re.compile(r"(?<!\d)\d{11}(?!\d)")
_ID_KEYWORD = re.compile(r"\b(bvn|nin|national\s+id|identity\s+number)\b", re.I)
# Nigerian mobile numbers: 070x, 080x, 081x, 090x, 091x ...
_NG_PHONE = re.compile(r"^0[789][01]\d{8}$")
_SECRET_AFTER_KEYWORD = re.compile(
    r"\b(pin|password|passcode|cvv|cvc|otp\s+for\s+(?:my\s+)?(?:bank|card))\b(\s*(?:is|:|=|-)?\s*)(\S+)",
    re.I,
)


@dataclass
class Redaction:
    text: str
    removed: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.removed)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def redact(text: str) -> Redaction:
    removed: list[str] = []

    def card(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            removed.append("card number")
            return "[card number removed]"
        return m.group(0)

    text = _CARD.sub(card, text)

    has_id_keyword = bool(_ID_KEYWORD.search(text))

    def eleven(m: re.Match) -> str:
        n = m.group(0)
        # Ordinary 11-digit phone numbers must survive. Treat a number as BVN/NIN when:
        #  - it starts with 22 (all BVNs do), or
        #  - "BVN"/"NIN" appears right before it, or
        #  - the message mentions BVN/NIN and the number is not shaped like a phone number.
        labelled = re.search(rf"\b(bvn|nin)\b\D{{0,15}}{n}", text, re.I)
        if n.startswith("22") or labelled or (has_id_keyword and not _NG_PHONE.match(n)):
            removed.append("BVN/NIN")
            return "[ID number removed]"
        return n

    text = _ELEVEN.sub(eleven, text)

    def secret(m: re.Match) -> str:
        removed.append(m.group(1).lower())
        return f"{m.group(1)}{m.group(2)}[removed]"

    text = _SECRET_AFTER_KEYWORD.sub(secret, text)
    return Redaction(text=text, removed=removed)
