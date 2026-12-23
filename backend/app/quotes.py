"""Quote estimates from the insurer's own rates, and the requests (quotes and call-backs) agents follow up.

Prices are never invented: every number comes from a Rate row an admin entered. If a rate the
calculation needs has not been set, there is no automatic estimate and the team prices the request.
"""

import re
import secrets
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product, Rate

# ---- Rates the calculations use -------------------------------------------------------------
# (key, default label, unit). Admins set the values on the Quotes page. For health, the label of a
# plan rate is the plan's name, which the admin can change.

RateUnit = Literal["percent", "naira", "multiplier"]

RATE_SCHEMA: dict[str, list[tuple[str, str, RateUnit]]] = {
    "motor": [
        ("comprehensive_rate", "Comprehensive rate (% of vehicle value)", "percent"),
        ("comprehensive_minimum", "Comprehensive minimum premium", "naira"),
        ("third_party_flat", "Third Party Only premium", "naira"),
        ("commercial_loading", "Extra for commercial use (%)", "percent"),
    ],
    "health": [
        ("plan_1", "Essential", "naira"),
        ("plan_2", "Standard", "naira"),
        ("plan_3", "Premium", "naira"),
        ("age_0_17", "Age 0-17 multiplier", "multiplier"),
        ("age_18_35", "Age 18-35 multiplier", "multiplier"),
        ("age_36_50", "Age 36-50 multiplier", "multiplier"),
        ("age_51_65", "Age 51-65 multiplier", "multiplier"),
        ("age_66_plus", "Age 66 and over multiplier", "multiplier"),
    ],
    "life": [
        ("per_1000_18_35", "Yearly premium per NGN 1,000 of cover, age 18-35", "naira"),
        ("per_1000_36_50", "Yearly premium per NGN 1,000 of cover, age 36-50", "naira"),
        ("per_1000_51_65", "Yearly premium per NGN 1,000 of cover, age 51-65", "naira"),
    ],
    "home_business": [
        ("building_rate", "Building rate (% of building value)", "percent"),
        ("contents_rate", "Contents rate (% of contents value)", "percent"),
        ("business_loading", "Extra for business premises (%)", "percent"),
        ("minimum_premium", "Minimum premium", "naira"),
    ],
    "general_asset": [
        ("asset_rate", "Rate (% of item value)", "percent"),
        ("older_item_loading", "Extra for items older than 3 years (%)", "percent"),
        ("minimum_premium", "Minimum premium", "naira"),
    ],
}

HEALTH_PLANS = ("plan_1", "plan_2", "plan_3")
UNIT_LIMITS: dict[str, tuple[Decimal, Decimal]] = {
    "percent": (Decimal("0"), Decimal("100")),
    "naira": (Decimal("0"), Decimal("10000000000")),
    "multiplier": (Decimal("0"), Decimal("20")),
}


def rate_values(db: Session, product: Product) -> dict[str, Rate]:
    return {r.key: r for r in db.scalars(select(Rate).where(Rate.product_id == product.id))}


def missing_rates(db: Session, product: Product) -> list[str]:
    """Labels of the rates that must be set before automatic estimates work. For health, one priced
    plan is enough (unpriced plans are simply not offered)."""
    rates = rate_values(db, product)
    missing = [label for key, label, _ in RATE_SCHEMA[product.code]
               if key not in rates and not (product.code == "health" and key in HEALTH_PLANS)]
    if product.code == "health" and not any(k in rates for k in HEALTH_PLANS):
        missing.insert(0, "at least one plan price")
    return missing


def health_plan_names(db: Session, product: Product) -> dict[str, str]:
    """plan key -> name, for the plans that have a price set."""
    rates = rate_values(db, product)
    return {k: rates[k].label for k in HEALTH_PLANS if k in rates}


# ---- What we ask for each product ----------------------------------------------------------

MAX_VALUE = 50_000_000_000  # NGN 50bn: anything above is a typo


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MotorDetails(_Strict):
    cover_type: Literal["comprehensive", "third_party"]
    vehicle: str = Field(min_length=2, max_length=80, description="make, model and year")
    use: Literal["private", "commercial"] = "private"
    vehicle_value: int | None = Field(default=None, ge=100_000, le=MAX_VALUE)


class HealthDetails(_Strict):
    plan: str = Field(description="plan key, e.g. plan_1")
    ages: list[int] = Field(min_length=1, max_length=10)

    @field_validator("ages")
    @classmethod
    def _ages(cls, v: list[int]) -> list[int]:
        if any(a < 0 or a > 100 for a in v):
            raise ValueError("Each age must be between 0 and 100")
        return v


class LifeDetails(_Strict):
    age: int = Field(ge=18, le=75)
    sum_assured: int = Field(ge=100_000, le=MAX_VALUE)
    term_years: int = Field(ge=1, le=40)


class HomeBusinessDetails(_Strict):
    property_type: Literal["home", "business"]
    location: str = Field(min_length=2, max_length=120, description="town or area")
    building_value: int = Field(default=0, ge=0, le=MAX_VALUE)
    contents_value: int = Field(default=0, ge=0, le=MAX_VALUE)


class AssetItem(_Strict):
    item: str = Field(min_length=2, max_length=80)
    value: int = Field(ge=1_000, le=MAX_VALUE)
    age_years: int = Field(default=0, ge=0, le=50)


class AssetDetails(_Strict):
    items: list[AssetItem] = Field(min_length=1, max_length=10)


DETAIL_MODELS: dict[str, type[_Strict]] = {
    "motor": MotorDetails,
    "health": HealthDetails,
    "life": LifeDetails,
    "home_business": HomeBusinessDetails,
    "general_asset": AssetDetails,
}

QUESTIONS: dict[str, list[str]] = {
    "motor": [
        "cover_type: 'comprehensive' or 'third_party'",
        "vehicle: make, model and year, e.g. 'Toyota Corolla 2018'",
        "use: 'private' or 'commercial' (carrying passengers or goods for money, ride-hailing, deliveries)",
        "vehicle_value: the car's value in naira (needed for comprehensive only)",
    ],
    "health": [
        "plan: one of the plan keys listed in 'plans'",
        "ages: the age of each person to cover, e.g. [34, 31, 4]",
    ],
    "life": [
        "age: the age of the person to be insured",
        "sum_assured: the amount of cover in naira",
        "term_years: how many years of cover",
    ],
    "home_business": [
        "property_type: 'home' or 'business'",
        "location: town or area",
        "building_value: cost to rebuild in naira (0 if renting / not covering the building)",
        "contents_value: value of contents or stock in naira (0 if not covering contents)",
    ],
    "general_asset": [
        "items: for each item, item (e.g. 'iPhone 15'), value in naira, and age_years",
    ],
}


class QuoteError(ValueError):
    """Bad input for a quote: the message is safe to show to the assistant and the customer."""


def parse_details(product_code: str, details: dict, plan_keys: set[str] | None = None) -> _Strict:
    model = DETAIL_MODELS.get(product_code)
    if model is None:
        raise QuoteError("Unknown product")
    try:
        parsed = model.model_validate(details or {})
    except ValidationError as e:
        first = e.errors()[0]
        where = ".".join(str(x) for x in first["loc"]) or "details"
        raise QuoteError(f"{where}: {first['msg'].removeprefix('Value error, ')}") from None
    if isinstance(parsed, MotorDetails) and parsed.cover_type == "comprehensive" and not parsed.vehicle_value:
        raise QuoteError("vehicle_value: needed for comprehensive cover")
    if isinstance(parsed, HomeBusinessDetails) and not (parsed.building_value or parsed.contents_value):
        raise QuoteError("Give a building value, a contents value, or both")
    if isinstance(parsed, HealthDetails) and plan_keys is not None and parsed.plan not in plan_keys:
        raise QuoteError(f"plan: choose one of {sorted(plan_keys) or 'the plans our team will tell you about'}")
    return parsed


# ---- The calculation ------------------------------------------------------------------------


@dataclass
class Estimate:
    amount: Decimal | None  # None: our team prices it
    lines: list[str]
    missing: list[str]  # labels of rates that are not set

    def as_breakdown(self) -> dict:
        return {"lines": self.lines, "missing": self.missing}


def _naira(x: Decimal) -> Decimal:
    return x.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def fmt(x: Decimal | int) -> str:
    return f"NGN {int(x):,}"


class _Rates:
    def __init__(self, product_code: str, rows: dict[str, Rate]):
        self.rows = rows
        self.labels = {k: label for k, label, _ in RATE_SCHEMA[product_code]}
        self.missing: list[str] = []

    def get(self, key: str) -> Decimal | None:
        row = self.rows.get(key)
        if row is None or row.value is None:
            label = self.labels.get(key, key)
            if label not in self.missing:
                self.missing.append(label)
            return None
        return Decimal(row.value)


def _age_key(age: int) -> str:
    if age <= 17:
        return "age_0_17"
    if age <= 35:
        return "age_18_35"
    if age <= 50:
        return "age_36_50"
    if age <= 65:
        return "age_51_65"
    return "age_66_plus"


def estimate(db: Session, product: Product, d: _Strict) -> Estimate:
    r = _Rates(product.code, rate_values(db, product))
    lines: list[str] = []
    total: Decimal | None = None
    pct = Decimal("100")

    if isinstance(d, MotorDetails):
        loading = r.get("commercial_loading") if d.use == "commercial" else Decimal(0)
        if d.cover_type == "third_party":
            flat = r.get("third_party_flat")
            if flat is not None and loading is not None:
                total = flat
                lines.append(f"Third Party Only: {fmt(flat)}")
        else:
            rate, minimum = r.get("comprehensive_rate"), r.get("comprehensive_minimum")
            if rate is not None and minimum is not None and loading is not None:
                base = _naira(Decimal(d.vehicle_value) * rate / pct)
                lines.append(f"Comprehensive: {rate}% of {fmt(d.vehicle_value)} = {fmt(base)}")
                if base < minimum:
                    lines.append(f"Raised to the minimum premium of {fmt(minimum)}")
                total = max(base, minimum)
        if total is not None and d.use == "commercial" and loading:
            extra = _naira(total * loading / pct)
            lines.append(f"Commercial use: +{loading}% = {fmt(extra)}")
            total += extra

    elif isinstance(d, HealthDetails):
        price = r.get(d.plan)
        name = r.rows[d.plan].label if d.plan in r.rows else d.plan
        subtotal = Decimal(0)
        ok = price is not None
        for age in d.ages:
            mult = r.get(_age_key(age))
            if price is None or mult is None:
                ok = False
                continue
            each = _naira(price * mult)
            lines.append(f"{name} plan, age {age}: {fmt(price)} x {mult} = {fmt(each)}")
            subtotal += each
        total = subtotal if ok else None

    elif isinstance(d, LifeDetails):
        if d.age > 65:
            lines.append("Our team prices cover for people over 65 individually.")
        else:
            key = "per_1000_18_35" if d.age <= 35 else "per_1000_36_50" if d.age <= 50 else "per_1000_51_65"
            per = r.get(key)
            if per is not None:
                total = _naira(Decimal(d.sum_assured) / Decimal(1000) * per)
                lines.append(f"{fmt(d.sum_assured)} of cover at {fmt(per)} per NGN 1,000 = {fmt(total)} a year")

    elif isinstance(d, HomeBusinessDetails):
        parts: list[Decimal] = []
        ok = True
        for value, key, what in ((d.building_value, "building_rate", "Building"),
                                 (d.contents_value, "contents_rate", "Contents")):
            if value:
                rate = r.get(key)
                if rate is None:
                    ok = False
                    continue
                part = _naira(Decimal(value) * rate / pct)
                lines.append(f"{what}: {rate}% of {fmt(value)} = {fmt(part)}")
                parts.append(part)
        loading = r.get("business_loading") if d.property_type == "business" else Decimal(0)
        minimum = r.get("minimum_premium")
        if ok and loading is not None and minimum is not None:
            total = sum(parts, Decimal(0))
            if loading:
                extra = _naira(total * loading / pct)
                lines.append(f"Business premises: +{loading}% = {fmt(extra)}")
                total += extra
            if total < minimum:
                lines.append(f"Raised to the minimum premium of {fmt(minimum)}")
                total = minimum

    elif isinstance(d, AssetDetails):
        rate, older, minimum = r.get("asset_rate"), r.get("older_item_loading"), r.get("minimum_premium")
        if rate is not None and older is not None and minimum is not None:
            total = Decimal(0)
            for it in d.items:
                part = _naira(Decimal(it.value) * rate / pct)
                note = ""
                if it.age_years > 3 and older:
                    part = _naira(part * (pct + older) / pct)
                    note = f" (+{older}% as it is over 3 years old)"
                lines.append(f"{it.item}: {rate}% of {fmt(it.value)}{note} = {fmt(part)}")
                total += part
            if total < minimum:
                lines.append(f"Raised to the minimum premium of {fmt(minimum)}")
                total = minimum

    if r.missing:
        total = None
    if total is not None:
        lines.append(f"Estimated yearly premium: {fmt(total)}")
    return Estimate(amount=total, lines=lines, missing=r.missing)


# ---- Contact details and references ----------------------------------------------------------

_PHONE_CHARS = re.compile(r"^[0-9+()\- ]{7,24}$")
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")


def clean_phone(phone: str) -> str:
    phone = (phone or "").strip()
    digits = re.sub(r"\D", "", phone)
    if not _PHONE_CHARS.match(phone) or not 7 <= len(digits) <= 15:
        raise QuoteError("phone: give a phone number with its digits, e.g. 0803 123 4567")
    return phone


def clean_email(email: str | None) -> str | None:
    email = (email or "").strip()
    if not email:
        return None
    if len(email) > 255 or not _EMAIL.match(email):
        raise QuoteError("email: that does not look like an email address")
    return email


def clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", (name or "").strip())
    if not 2 <= len(name) <= 160:
        raise QuoteError("full_name: give the person's name")
    return name


def new_reference(prefix: str) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I
    return f"{prefix}-" + "".join(secrets.choice(alphabet) for _ in range(6))


REQUEST_STATUSES = ("new", "contacted", "quoted", "won", "lost", "closed")
