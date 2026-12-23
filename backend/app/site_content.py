"""Editable website text (Staff → Website).

Stored as one JSON setting. Anything an admin has not changed falls back to the
defaults here, so new fields can be added later without a migration. Text is shown
as plain text on the website (never as HTML). "{assistant}" and "{company}" are
replaced with the current names.
"""

import copy
import json

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.models import AppSetting

CONTENT_KEY = "site_content"

S = 80  # short text (headings, buttons)
M = 200  # one sentence
L = 600  # paragraph


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TitleText(_Strict):
    title: str = Field(max_length=S)
    text: str = Field(max_length=M)


class Hero(_Strict):
    badge: str = Field(max_length=S)
    title: str = Field(max_length=M)
    highlight: str = Field(max_length=S)
    subtitle: str = Field(max_length=L)
    primary_button: str = Field(min_length=1, max_length=40)
    secondary_button: str = Field(max_length=40)
    points: list[str] = Field(max_length=4)


class SectionIntro(_Strict):
    show: bool = True
    eyebrow: str = Field(max_length=S)
    title: str = Field(max_length=M)
    subtitle: str = Field(max_length=L)


class ItemsSection(SectionIntro):
    items: list[TitleText] = Field(max_length=4)


class HelpCard(_Strict):
    show: bool = True
    title: str = Field(max_length=S)
    text: str = Field(max_length=M)
    button: str = Field(max_length=40)


class Faq(_Strict):
    q: str = Field(min_length=1, max_length=M)
    a: str = Field(min_length=1, max_length=L)


class FaqSection(_Strict):
    show: bool = True
    eyebrow: str = Field(max_length=S)
    title: str = Field(max_length=M)
    items: list[Faq] = Field(max_length=20)


class Trust(_Strict):
    show: bool = True
    items: list[TitleText] = Field(max_length=4)


class Cta(_Strict):
    show: bool = True
    title: str = Field(max_length=M)
    highlight: str = Field(max_length=S)
    subtitle: str = Field(max_length=M)


class Footer(_Strict):
    tagline: str = Field(max_length=M)


class SiteContent(_Strict):
    hero: Hero
    trust: Trust
    products: SectionIntro
    help_card: HelpCard
    how: ItemsSection
    claims: ItemsSection
    faq: FaqSection
    cta: Cta
    footer: Footer


DEFAULT_CONTENT: dict = {
    "hero": {
        "badge": "{assistant} is online now, day and night",
        "title": "Insurance that answers",
        "highlight": "the moment you ask.",
        "subtitle": "Ask about your cover, get a quote, report a claim or renew your policy with {assistant}. "
                    "Every answer comes straight from our own documents, and a real person is one tap away.",
        "primary_button": "Start a chat",
        "secondary_button": "Report a claim",
        "points": ["Answers cite our documents", "No guessing, ever", "Talk to a person any time",
                   "Your data stays private"],
    },
    "trust": {
        "show": True,
        "items": [
            {"title": "24/7 answers", "text": "No queues, no office hours."},
            {"title": "Straight from the policy", "text": "Every answer names its source."},
            {"title": "Real people on hand", "text": "Our team can join your chat."},
            {"title": "Claims made simple", "text": "Report and follow your claim in the chat."},
        ],
    },
    "products": {
        "show": True,
        "eyebrow": "Our cover",
        "title": "Protection for everything that matters to you",
        "subtitle": "Pick a product to get a quote, or ask {assistant} anything about it.",
    },
    "help_card": {
        "show": True,
        "title": "Not sure what you need?",
        "text": "Tell {assistant} what you want to protect. It will explain your options in plain words.",
        "button": "Help me choose",
    },
    "how": {
        "show": True,
        "eyebrow": "How it works",
        "title": "One conversation for everything",
        "subtitle": "{assistant} handles the everyday work, and our team steps in whenever a person should.",
        "items": [
            {"title": "Clear answers about your cover",
             "text": "{assistant} reads our published documents and tells you which document and page the answer "
                     "comes from. If they don't say, {assistant} says so and offers a person."},
            {"title": "Quotes in minutes",
             "text": "Answer a few simple questions, one at a time, and an agent confirms the final price."},
            {"title": "Report a claim from your phone",
             "text": "Tell us what happened, upload photos and documents, and get a claim number."},
            {"title": "Renew without the paperwork",
             "text": "We remind you before your policy ends. Renew in the same chat in a few taps."},
        ],
    },
    "claims": {
        "show": True,
        "eyebrow": "Claims",
        "title": "When something goes wrong, we move fast",
        "subtitle": "Report your claim any time of day. A claims officer reviews every claim, and you can follow "
                    "each step in the chat.",
        "items": [
            {"title": "Confirm it's you", "text": "Enter your policy number and the one-time code we send you."},
            {"title": "Tell us what happened", "text": "Date, place and what happened. \"I don't know\" is a fine answer."},
            {"title": "Add photos and documents", "text": "Upload pictures, receipts or a police report securely."},
            {"title": "Get your claim number", "text": "A claims officer reviews it and keeps you updated."},
        ],
    },
    "faq": {
        "show": True,
        "eyebrow": "Questions",
        "title": "Good to know",
        "items": [
            {"q": "Is {assistant} a real person?",
             "a": "No. {assistant} is an AI assistant, and it will always tell you so. Tap \"Talk to a person\" in "
                  "the chat at any time and a member of our team will join."},
            {"q": "What if {assistant} doesn't know the answer?",
             "a": "{assistant} only answers from our own published documents. If they don't cover your question, "
                  "it says so and offers to connect you to our team, rather than guessing."},
            {"q": "Can the assistant approve my claim?",
             "a": "No. Every claim is reviewed and decided by a member of our claims team. The assistant collects "
                  "your details and keeps you updated."},
            {"q": "Is my information safe?",
             "a": "We only ask for what we need. Never share card numbers, PINs, passwords, BVN or NIN in the chat; "
                  "if you do, they are removed automatically."},
        ],
    },
    "cta": {
        "show": True,
        "title": "Got a question about your cover?",
        "highlight": "Ask it now.",
        "subtitle": "{assistant} replies in seconds, any time of day.",
    },
    "footer": {"tagline": "Insurance help any time of day, with real people behind every decision."},
}

# Three short points under each product card, until an admin changes them.
DEFAULT_PRODUCT_POINTS = {
    "motor": ["Cars, buses and commercial vehicles", "Ask what your policy covers", "Report a claim in the chat"],
    "health": ["Plans for individuals and families", "Ask what your plan covers", "Help any time in the chat"],
    "life": ["Protection for your loved ones", "Ask about our life cover", "Talk to our team in private"],
    "home_business": ["Homes, shops and offices", "Ask what your policy covers", "Report a claim in the chat"],
    "general_asset": ["Phones, laptops and generators", "Ask what your cover includes", "Report a claim in the chat"],
}


def _merge(default, stored):
    """Fill anything missing from `stored` with the default, recursively (lists are taken whole)."""
    if isinstance(default, dict) and isinstance(stored, dict):
        return {k: _merge(v, stored.get(k)) if k in stored else copy.deepcopy(v) for k, v in default.items()}
    return copy.deepcopy(default) if stored is None else stored


def load_content(db: Session) -> dict:
    row = db.get(AppSetting, CONTENT_KEY)
    stored = {}
    if row:
        try:
            stored = json.loads(row.value)
        except ValueError:
            stored = {}
    merged = _merge(DEFAULT_CONTENT, stored)
    try:
        return SiteContent.model_validate(merged).model_dump()
    except ValueError:
        return copy.deepcopy(DEFAULT_CONTENT)  # never break the website over a bad saved value


def save_content(db: Session, content: SiteContent) -> dict:
    data = content.model_dump()
    row = db.get(AppSetting, CONTENT_KEY)
    if row is None:
        db.add(AppSetting(key=CONTENT_KEY, value=json.dumps(data)))
    else:
        row.value = json.dumps(data)
    return data
