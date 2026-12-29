"""Database schema for the Kobara Insurance demo.

Status and role values are plain strings validated in code (portable across
Postgres and SQLite, and easy to extend without enum migrations).
"""

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    LargeBinary,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false as sa_false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Timezone-aware UTC datetimes on every database.

    Postgres stores timestamptz; SQLite drops the zone, so values read back are
    marked as UTC here. API responses therefore always carry "+00:00".
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc) if value is not None else None

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value


# ---- Allowed values ---------------------------------------------------------

STAFF_ROLES = ("admin", "agent", "claims_officer")
PRODUCT_CODES = ("motor", "health", "life", "home_business", "general_asset")
POLICY_STATUSES = ("active", "expired", "renewal_requested", "cancelled")
CLAIM_STATUSES = ("submitted", "under_review", "more_info_needed", "approved", "rejected", "paid")
QUOTE_STATUSES = ("new", "contacted", "quoted", "won", "lost")
CONVERSATION_MODES = ("ai", "staff")
MESSAGE_SENDERS = ("customer", "ai", "staff", "system", "tool")
CONSENT_TYPES = ("data_processing", "contact", "marketing")
ACTOR_TYPES = ("staff", "ai", "customer", "system")

Money = Numeric(14, 2)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


# ---- Staff ------------------------------------------------------------------


class StaffUser(TimestampMixin, Base):
    __tablename__ = "staff_users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Bumped on logout / password change to invalidate existing session cookies.
    session_version: Mapped[int] = mapped_column(Integer, default=1)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # Set when an admin creates the account or resets the password: the person must choose their own.
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    password_changed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # Two-step login (authenticator app). Secrets are Fernet-encrypted (app/crypto.py).
    totp_secret: Mapped[str | None] = mapped_column(Text)
    totp_pending_secret: Mapped[str | None] = mapped_column(Text)  # during set-up, before the first code
    totp_last_step: Mapped[int | None] = mapped_column(Integer)  # stops a code being used twice


# ---- Customers & products ---------------------------------------------------


class Customer(TimestampMixin, Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str] = mapped_column(String(32), index=True)
    email: Mapped[str | None] = mapped_column(String(255), index=True)

    policies: Mapped[list["Policy"]] = relationship(back_populates="customer")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    tagline: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)  # shown on the website
    points: Mapped[list | None] = mapped_column(JSON)  # short bullet points on the website card

    rates: Mapped[list["Rate"]] = relationship(back_populates="product", order_by="Rate.id")


class Rate(Base):
    """Editable sample rates. The backend estimate formula reads these by key."""

    __tablename__ = "rates"
    __table_args__ = (UniqueConstraint("product_id", "key", name="uq_rate_product_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(160))
    value: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    unit: Mapped[str] = mapped_column(String(32))  # percent | naira | multiplier
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))

    product: Mapped[Product] = relationship(back_populates="rates")


# ---- Policies & documents ---------------------------------------------------


class Policy(TimestampMixin, Base):
    __tablename__ = "policies"

    id: Mapped[int] = mapped_column(primary_key=True)
    policy_number: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    start_date: Mapped[date] = mapped_column(Date)
    expiry_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(32), default="active")
    premium: Mapped[Decimal] = mapped_column(Money)
    sum_insured: Mapped[Decimal] = mapped_column(Money)
    details: Mapped[dict] = mapped_column(JSON, default=dict)  # e.g. vehicle, property
    renewal_requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    customer: Mapped[Customer] = relationship(back_populates="policies")
    product: Mapped[Product] = relationship()


class KnowledgeDocument(TimestampMixin, Base):
    """A file an admin uploaded to train the bot (policy wordings, product guides, company info).

    Its text is split into passages (KnowledgeChunk). Only status='published' documents are
    used for customers; 'draft' ones can be tried on the admin test screen first.
    """

    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(255))  # original name, for display only
    storage_name: Mapped[str] = mapped_column(String(80), unique=True)  # random name on disk
    file_size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    pages: Mapped[int] = mapped_column(Integer)
    text_chars: Mapped[int] = mapped_column(Integer)
    product: Mapped[str | None] = mapped_column(String(32))  # product code, or None for general info
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | published
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))
    published_by_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    times_used: Mapped[int] = mapped_column(Integer, default=0)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    chunks: Mapped[list["KnowledgeChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="KnowledgeChunk.ordinal")


class KnowledgeChunk(Base):
    """One passage of a document's text, the unit the bot searches and quotes."""

    __tablename__ = "knowledge_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True)
    ordinal: Mapped[int] = mapped_column(Integer)
    page: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)

    document: Mapped[KnowledgeDocument] = relationship(back_populates="chunks")


# ---- Conversations ----------------------------------------------------------


VISITOR_TYPES = ("customer", "prospect", "investor", "other")


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # Contact details collected before a visitor starts chat. These do not imply identity verification.
    contact_name: Mapped[str | None] = mapped_column(String(160))
    contact_email: Mapped[str | None] = mapped_column(String(255))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    # Set by the server after successful one-time-code verification only.
    verified_customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"))
    verified_until: Mapped[datetime | None] = mapped_column(UTCDateTime())
    mode: Mapped[str] = mapped_column(String(16), default="ai")  # ai | staff
    assigned_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(16), default="open")  # open | closed
    handover_reason: Mapped[str | None] = mapped_column(String(255))
    handover_summary: Mapped[str | None] = mapped_column(Text)
    # Who the visitor is, as the assistant (or staff) judged it: customer | prospect | investor | other.
    visitor_type: Mapped[str | None] = mapped_column(String(16), index=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", order_by="Message.id", cascade="all, delete-orphan"
    )
    assigned_staff: Mapped[StaffUser | None] = relationship()


class Message(TimestampMixin, Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    sender: Mapped[str] = mapped_column(String(16))  # customer | ai | staff | system | tool (hidden)
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))
    content: Mapped[str] = mapped_column(Text)
    # Raw tool-call / tool-result blocks for replaying AI context (never shown to customers).
    meta: Mapped[dict | None] = mapped_column(JSON)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class VerificationCode(TimestampMixin, Base):
    """One-time codes. Only a hash is stored; codes are never logged."""

    __tablename__ = "verification_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    policy_id: Mapped[int] = mapped_column(ForeignKey("policies.id", ondelete="CASCADE"))
    code_hash: Mapped[str] = mapped_column(String(128))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


# ---- Quotes -----------------------------------------------------------------


class QuoteRequest(TimestampMixin, Base):
    __tablename__ = "quote_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    # quote: a price request for a product | callback: "please contact me" about anything
    kind: Mapped[str] = mapped_column(String(16), default="quote", index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"))
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id", ondelete="SET NULL"))
    consent_id: Mapped[int | None] = mapped_column(ForeignKey("consents.id", ondelete="SET NULL"))
    full_name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(255))
    topic: Mapped[str | None] = mapped_column(Text)  # what they want, in their words (call-backs)
    visitor_type: Mapped[str | None] = mapped_column(String(16))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    estimate: Mapped[Decimal | None] = mapped_column(Money)
    estimate_breakdown: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="new")
    assigned_agent_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)

    product: Mapped[Product] = relationship()
    assigned_agent: Mapped[StaffUser | None] = relationship()


# ---- Claims -----------------------------------------------------------------


class Claim(TimestampMixin, Base):
    __tablename__ = "claims"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_number: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    policy_id: Mapped[int] = mapped_column(ForeignKey("policies.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id", ondelete="SET NULL"))
    incident_date: Mapped[date | None] = mapped_column(Date)
    incident_time: Mapped[str | None] = mapped_column(String(16))
    location: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    estimated_loss: Mapped[Decimal | None] = mapped_column(Money)
    details: Mapped[dict] = mapped_column(JSON, default=dict)  # product-specific extras
    status: Mapped[str] = mapped_column(String(24), default="submitted")
    # Date the insurer was notified: drives the NIIRA 2025 60-day settlement clock.
    notified_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    assigned_officer_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    policy: Mapped[Policy] = relationship()
    customer: Mapped[Customer] = relationship()
    assigned_officer: Mapped[StaffUser | None] = relationship(foreign_keys=[assigned_officer_id])
    files: Mapped[list["ClaimFile"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    events: Mapped[list["ClaimEvent"]] = relationship(
        back_populates="claim", order_by="ClaimEvent.id", cascade="all, delete-orphan"
    )


class ClaimFile(TimestampMixin, Base):
    __tablename__ = "claim_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)  # random name
    original_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | uploaded | rejected

    claim: Mapped[Claim] = relationship(back_populates="files")


class ClaimEvent(TimestampMixin, Base):
    __tablename__ = "claim_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    from_status: Mapped[str | None] = mapped_column(String(24))
    to_status: Mapped[str] = mapped_column(String(24))
    note: Mapped[str | None] = mapped_column(Text)
    actor_type: Mapped[str] = mapped_column(String(16))
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))

    claim: Mapped[Claim] = relationship(back_populates="events")
    staff: Mapped[StaffUser | None] = relationship()


# ---- Renewals ---------------------------------------------------------------


class RenewalReminder(TimestampMixin, Base):
    __tablename__ = "renewal_reminders"
    __table_args__ = (UniqueConstraint("policy_id", "reminder_date", name="uq_reminder_policy_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    policy_id: Mapped[int] = mapped_column(ForeignKey("policies.id", ondelete="CASCADE"), index=True)
    reminder_date: Mapped[date] = mapped_column(Date)
    days_before: Mapped[int] = mapped_column(Integer)
    channel: Mapped[str] = mapped_column(String(16), default="email")
    subject: Mapped[str | None] = mapped_column(String(255))
    body: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    delivery: Mapped[str] = mapped_column(String(16), default="preview")  # preview | sent | failed

    policy: Mapped[Policy] = relationship()


# ---- Consent, settings, audit -----------------------------------------------


class Consent(TimestampMixin, Base):
    __tablename__ = "consents"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id", ondelete="SET NULL"))
    consent_type: Mapped[str] = mapped_column(String(32))
    granted: Mapped[bool] = mapped_column(Boolean)
    wording: Mapped[str] = mapped_column(Text)  # exact text shown at the time


class AppSetting(Base):
    """Branding and assistant settings (company name, colours, phone, ...)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)


AI_KEY_STATUSES = ("untested", "ok", "rate_limited", "invalid", "error")


class AIKey(TimestampMixin, Base):
    """Extra AI provider keys added by an admin. Tried in `priority` order after the
    .env key; a key that is rate limited or out of quota is skipped until it recovers."""

    __tablename__ = "ai_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(80))
    provider: Mapped[str] = mapped_column(String(32), default="groq")  # groq | openai | custom
    base_url: Mapped[str | None] = mapped_column(String(255))
    model: Mapped[str] = mapped_column(String(120))
    key_encrypted: Mapped[str] = mapped_column(Text)  # Fernet, see app.crypto
    key_last4: Mapped[str] = mapped_column(String(8))
    priority: Mapped[int] = mapped_column(Integer, default=100)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(16), default="untested")
    last_error: Mapped[str | None] = mapped_column(String(500))
    last_error_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    cooldown_until: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))


class KnowledgeEntry(TimestampMixin, Base):
    """An answer written and approved by the company's admins ("training" the bot).

    When a customer's question matches, the entry is given to the AI as reference
    material for that turn. `product` is a product code, not a foreign key, so
    entries survive a demo-data reset.
    """

    __tablename__ = "knowledge_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    question: Mapped[str] = mapped_column(String(300))
    answer: Mapped[str] = mapped_column(Text)
    keywords: Mapped[str | None] = mapped_column(String(300))  # other words customers use
    product: Mapped[str | None] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    source_message_id: Mapped[int | None] = mapped_column(Integer, index=True)  # unanswered AI message it fixes
    times_used: Mapped[int] = mapped_column(Integer, default=0)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)


class AuditLog(TimestampMixin, Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_type: Mapped[str] = mapped_column(String(16))  # staff | ai | customer | system
    actor_id: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(32))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict | None] = mapped_column(JSON)
    ip_address: Mapped[str | None] = mapped_column(String(64))


class StoredFile(Base):
    """Uploaded files (policy PDFs, the logo) kept in the database, so they survive redeploys on hosts whose disk
    is wiped (Render). Never served directly: the routes that read them check permissions and file type."""

    __tablename__ = "stored_files"

    key: Mapped[str] = mapped_column(String(160), primary_key=True)  # e.g. documents/<hex>.pdf, branding/logo-<hex>.png
    content_type: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
