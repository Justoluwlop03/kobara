"""Start-up data.

- Setup (always): staff logins, branding settings and the product list. No prices, no
  policy wording, no customers: the insurer adds its own (documents through "Train the bot").
- Demo (only with --demo / "Reset demo data"): made-up customers, policies, claims, quotes
  and sample rates. Dates are relative to today so renewals line up with the reminders.

    python -m app.seed.seed                     # setup only; safe to run again
    python -m app.seed.seed --clear-sample-data # remove all customers, policies, claims, quotes, chats
    python -m app.seed.seed --demo              # replace business data with demo data
"""

import sys

import random
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import Base
from app.models import (
    AppSetting,
    KnowledgeEntry,
    Claim,
    ClaimEvent,
    Customer,
    Policy,
    Product,
    QuoteRequest,
    Rate,
    StaffUser,
)
from app.quotes import estimate as estimate_quote
from app.quotes import parse_details
from app.security import hash_password

DEFAULT_SETTINGS = {
    "company_name": "Kobara Insurance",
    "assistant_name": "Kobi",
    "logo_url": "",
    "primary_color": "#0F2A4A",
    "accent_color": "#12805C",
    "phone_number": "+234 800 000 0000",
    "emergency_number": "112",
    "working_hours": "Monday to Friday, 8am to 6pm (WAT)",
    "email": "",
    "address": "",
    "investor_relations_email": "",
    "investor_relations_phone": "",
    "welcome_message": (
        "Hello! I'm Kobi, Kobara Insurance's virtual assistant. I can answer questions about our cover, "
        "get you a quote, help you report a claim or renew a policy. How can I help today?"
    ),
}

# Product categories only. What each one covers comes from the insurer's uploaded documents.
PRODUCTS = [
    ("motor", "Motor Insurance", "Cover for your car, bus or commercial vehicle.",
     "Ask our assistant what our motor policies cover."),
    ("health", "Health Insurance", "Cover for you and your family's medical care.",
     "Ask our assistant about our health plans."),
    ("life", "Life Assurance", "Financial protection for the people who depend on you.",
     "Ask our assistant about our life cover."),
    ("home_business", "Home & Business", "Cover for your home, shop, office and what is inside.",
     "Ask our assistant what our property policies cover."),
    ("general_asset", "Gadgets & Valuables", "Cover for phones, laptops, generators and other valuables.",
     "Ask our assistant what our asset cover includes."),
]

# Sample prices for the demo only. (product, key, label, value, unit)
RATES = [
    ("motor", "comprehensive_rate", "Comprehensive rate (% of vehicle value)", "4.0", "percent"),
    ("motor", "comprehensive_minimum", "Comprehensive minimum premium", "45000", "naira"),
    ("motor", "third_party_flat", "Third Party Only premium", "15000", "naira"),
    ("motor", "commercial_loading", "Commercial use loading", "25", "percent"),
    ("health", "plan_1", "Essential", "85000", "naira"),
    ("health", "plan_2", "Standard", "180000", "naira"),
    ("health", "plan_3", "Premium", "420000", "naira"),
    ("health", "age_0_17", "Age 0-17 multiplier", "0.6", "multiplier"),
    ("health", "age_18_35", "Age 18-35 multiplier", "1.0", "multiplier"),
    ("health", "age_36_50", "Age 36-50 multiplier", "1.4", "multiplier"),
    ("health", "age_51_65", "Age 51-65 multiplier", "2.0", "multiplier"),
    ("health", "age_66_plus", "Age 66+ multiplier", "3.0", "multiplier"),
    ("life", "per_1000_18_35", "Annual premium per N1,000 cover, age 18-35", "1.8", "naira"),
    ("life", "per_1000_36_50", "Annual premium per N1,000 cover, age 36-50", "4.2", "naira"),
    ("life", "per_1000_51_65", "Annual premium per N1,000 cover, age 51-65", "9.5", "naira"),
    ("home_business", "building_rate", "Building rate (% of building value)", "0.15", "percent"),
    ("home_business", "contents_rate", "Contents rate (% of contents value)", "0.40", "percent"),
    ("home_business", "business_loading", "Business premises loading", "20", "percent"),
    ("home_business", "minimum_premium", "Minimum premium", "20000", "naira"),
    ("general_asset", "asset_rate", "Asset rate (% of item value)", "3.5", "percent"),
    ("general_asset", "older_item_loading", "Loading for items older than 3 years", "15", "percent"),
    ("general_asset", "minimum_premium", "Minimum premium", "10000", "naira"),
]

STAFF = [
    ("Adaeze Okafor", "admin@kobara.demo", "admin"),
    ("Tunde Bakare", "agent@kobara.demo", "agent"),
    ("Halima Yusuf", "agent2@kobara.demo", "agent"),
    ("Chinedu Eze", "claims@kobara.demo", "claims_officer"),
]

CUSTOMERS = [
    ("Ngozi Adeyemi", "+2348030000101", "ngozi.adeyemi@example.com"),
    ("Emeka Nwosu", "+2348030000102", "emeka.nwosu@example.com"),
    ("Funmilayo Ogunleye", "+2348030000103", "funmi.ogunleye@example.com"),
    ("Ibrahim Danjuma", "+2348030000104", "ibrahim.danjuma@example.com"),
    ("Chiamaka Obi", "+2348030000105", "chiamaka.obi@example.com"),
    ("Segun Akinola", "+2348030000106", "segun.akinola@example.com"),
    ("Aisha Bello", "+2348030000107", "aisha.bello@example.com"),
    ("Oluwaseun Fashola", "+2348030000108", "seun.fashola@example.com"),
    ("Kelechi Umeh", "+2348030000109", "kelechi.umeh@example.com"),
    ("Zainab Lawal", "+2348030000110", "zainab.lawal@example.com"),
    ("Babatunde Ojo", "+2348030000111", "tunde.ojo@example.com"),
    ("Grace Etim", "+2348030000112", "grace.etim@example.com"),
]

PREFIX = {"motor": "MTR", "health": "HLT", "life": "LIF", "home_business": "HMB", "general_asset": "GAS"}

# (customer index, product, days until expiry, status, premium, sum insured, details)
POLICIES = [
    (0, "motor", 1, "active", 520000, 13000000, {"make": "Toyota", "model": "Corolla", "year": 2019, "cover_type": "comprehensive", "use": "private", "plate": "LND-482-KJ"}),
    (1, "motor", 7, "active", 15000, 6500000, {"make": "Honda", "model": "Accord", "year": 2014, "cover_type": "third_party", "use": "private", "plate": "ABJ-221-XA"}),
    (2, "health", 14, "active", 360000, 3000000, {"plan_level": "silver", "people": 2}),
    (3, "home_business", 30, "active", 96000, 45000000, {"property_type": "shop", "location": "Kano"}),
    (4, "general_asset", 30, "active", 42000, 1200000, {"item": "Laptop", "description": "MacBook Pro 14"}),
    (5, "motor", 120, "active", 800000, 20000000, {"make": "Lexus", "model": "RX 350", "year": 2021, "cover_type": "comprehensive", "use": "private", "plate": "LSD-901-AB"}),
    (6, "health", 200, "active", 840000, 8000000, {"plan_level": "gold", "people": 2}),
    (7, "life", 2400, "active", 54000, 30000000, {"age_band": "18-35", "term_years": 10}),
    (8, "home_business", 75, "active", 52500, 30000000, {"property_type": "house", "location": "Enugu"}),
    (9, "motor", 7, "active", 375000, 7500000, {"make": "Toyota", "model": "Hiace", "year": 2017, "cover_type": "comprehensive", "use": "commercial", "plate": "KJA-334-TX"}),
    (10, "general_asset", 160, "active", 87500, 2500000, {"item": "Generator", "description": "Mikano 20kVA"}),
    (11, "health", 1, "active", 85000, 1000000, {"plan_level": "bronze", "people": 1}),
    (0, "home_business", 250, "active", 60000, 25000000, {"property_type": "apartment", "location": "Lekki, Lagos"}),
    (3, "motor", 300, "active", 280000, 7000000, {"make": "Kia", "model": "Sportage", "year": 2018, "cover_type": "comprehensive", "use": "private", "plate": "KAN-118-BC"}),
    (5, "life", 3000, "active", 210000, 50000000, {"age_band": "36-50", "term_years": 15}),
    (8, "general_asset", 14, "active", 28000, 800000, {"item": "Phone", "description": "Samsung Galaxy S25"}),
    (2, "motor", -20, "expired", 200000, 5000000, {"make": "Nissan", "model": "Almera", "year": 2016, "cover_type": "comprehensive", "use": "private", "plate": "OYO-554-FF"}),
    (6, "motor", 45, "active", 15000, 4000000, {"make": "Peugeot", "model": "406", "year": 2010, "cover_type": "third_party", "use": "private", "plate": "ABJ-778-PP"}),
]

# (policy index, status, days ago notified, description, location, estimated loss, extra details)
CLAIMS = [
    (0, "submitted", 1, "Rear bumper and boot damaged when another car hit me at a junction.", "Allen Avenue, Ikeja, Lagos", 850000,
     {"other_vehicles": "Grey Toyota Camry, plate LND-110-AA", "police_report": "No"}),
    (5, "under_review", 6, "Car was flooded after heavy rain while parked outside my house. Engine will not start.", "Lekki Phase 1, Lagos", 3200000,
     {"other_vehicles": "None", "police_report": "No"}),
    (3, "under_review", 12, "Burglars broke the shop door and took phones and accessories.", "Kantin Kwari Market, Kano", 2400000,
     {"cause": "Burglary with forced entry", "police_report": "Yes, Kano Central"}),
    (4, "more_info_needed", 18, "Laptop screen cracked after it fell from my desk.", "Victoria Island, Lagos", 450000,
     {"proof_of_ownership": "Requested"}),
    (9, "approved", 30, "Bus side mirror and door damaged by a truck that left the scene.", "Oshodi, Lagos", 600000,
     {"other_vehicles": "Unknown truck", "police_report": "Yes, Oshodi Division"}),
    (10, "rejected", 40, "Generator stopped working after many years of use.", "Ibadan, Oyo", 900000,
     {"cause": "Mechanical breakdown"}),
    (8, "paid", 70, "Storm blew part of the roof off.", "Independence Layout, Enugu", 1800000,
     {"cause": "Storm"}),
    (13, "submitted", 0, "Windscreen shattered by a stone on the expressway.", "Kano-Zaria Expressway", 180000,
     {"other_vehicles": "None", "police_report": "No"}),
]

STATUS_PATH = {
    "submitted": ["submitted"],
    "under_review": ["submitted", "under_review"],
    "more_info_needed": ["submitted", "under_review", "more_info_needed"],
    "approved": ["submitted", "under_review", "approved"],
    "rejected": ["submitted", "under_review", "rejected"],
    "paid": ["submitted", "under_review", "approved", "paid"],
}
STATUS_NOTES = {
    "under_review": "Claims officer assigned and reviewing evidence.",
    "more_info_needed": "Please upload proof of ownership (receipt or photo of the box with serial number).",
    "approved": "Claim admitted under section 2. Excess applies as per section 4.",
    "rejected": "Mechanical breakdown is excluded under General Asset policy, section 3(a).",
    "paid": "Settlement paid to the customer's account.",
}

# (customer name, phone, email, product, fields, status, days ago)
QUOTES = [
    ("Yemi Alade", "+2348091110001", "yemi.alade@example.com", "motor",
     {"cover_type": "comprehensive", "vehicle": "Toyota Camry 2020", "use": "private", "vehicle_value": 15000000}, "new", 0),
    ("Musa Garba", "+2348091110002", "musa.garba@example.com", "motor",
     {"cover_type": "comprehensive", "vehicle": "Toyota Hiace 2015", "use": "commercial", "vehicle_value": 9000000}, "contacted", 2),
    ("Bisi Coker", "+2348091110003", "bisi.coker@example.com", "health",
     {"plan": "plan_2", "ages": [44, 41, 12, 9]}, "new", 1),
    ("Uche Okeke", "+2348091110004", "uche.okeke@example.com", "life",
     {"age": 42, "sum_assured": 25000000, "term_years": 15}, "quoted", 5),
    ("Fatima Sani", "+2348091110005", "fatima.sani@example.com", "home_business",
     {"property_type": "business", "location": "Wuse Market, Abuja", "building_value": 0, "contents_value": 12000000}, "new", 1),
    ("Dapo Williams", "+2348091110006", "dapo.williams@example.com", "general_asset",
     {"items": [{"item": "Canon EOS R6 camera", "value": 2800000, "age_years": 2}]}, "won", 9),
    ("Chioma Nnaji", "+2348091110007", "chioma.nnaji@example.com", "motor",
     {"cover_type": "third_party", "vehicle": "Honda CR-V 2012", "use": "private"}, "lost", 14),
    ("Kunle Adebayo", "+2348091110008", "kunle.adebayo@example.com", "home_business",
     {"property_type": "home", "location": "Bodija, Ibadan", "building_value": 60000000, "contents_value": 8000000}, "contacted", 3),
    ("Amina Abubakar", "+2348091110009", "amina.abubakar@example.com", "health",
     {"plan": "plan_3", "ages": [29]}, "new", 0),
    ("Obinna Chukwu", "+2348091110010", "obinna.chukwu@example.com", "general_asset",
     {"items": [{"item": "Sumec Firman 7.5kVA generator", "value": 1300000, "age_years": 5}]}, "quoted", 6),
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


# Kept when business data is cleared: staff stay signed in, and the insurer keeps its
# website and branding (incl. product cards), AI keys and everything it trained the bot with. The audit trail is never cleared.
PRESERVED_TABLES = {"staff_users", "app_settings", "audit_log", "ai_keys", "knowledge_entries",
                    "knowledge_documents", "knowledge_chunks", "products", "stored_files"}


def clear_all(db: Session, keep: set[str] = PRESERVED_TABLES) -> None:
    for table in reversed(Base.metadata.sorted_tables):
        if table.name not in keep:
            db.execute(delete(table))
    if "knowledge_entries" in keep:
        # The chats they were written from are gone, and message ids get reused.
        db.execute(update(KnowledgeEntry).values(source_message_id=None))
    db.flush()


def seed_setup(db: Session) -> dict[str, Product]:
    """Settings, staff logins and product categories that are missing. Never overwrites."""
    settings = get_settings()
    existing_settings = {s.key for s in db.query(AppSetting).all()}
    for k, v in DEFAULT_SETTINGS.items():
        if k not in existing_settings:
            db.add(AppSetting(key=k, value=v))

    existing_staff = {u.email for u in db.query(StaffUser).all()}
    for name, email, role in STAFF:
        if email not in existing_staff:
            db.add(StaffUser(name=name, email=email, role=role,
                             password_hash=hash_password(settings.demo_staff_password)))

    products = {p.code: p for p in db.query(Product).all()}
    for i, (code, name, tagline, desc) in enumerate(PRODUCTS):
        if code not in products:
            products[code] = Product(code=code, name=name, tagline=tagline, description=desc, sort_order=i)
            db.add(products[code])
    db.flush()
    return products


def seed(db: Session, today: date | None = None, demo: bool = True) -> None:
    products = seed_setup(db)
    if demo:
        seed_demo(db, products, today)


def seed_demo(db: Session, products: dict[str, Product], today: date | None = None) -> None:
    today = today or date.today()
    rng = random.Random(2026)
    staff = {u.email: u for u in db.query(StaffUser).all()}
    agents = [u for u in staff.values() if u.role == "agent"]
    officer = next(u for u in staff.values() if u.role == "claims_officer")

    for code, key, label, value, unit in RATES:
        db.add(Rate(product_id=products[code].id, key=key, label=label, value=Decimal(value), unit=unit))

    customers = []
    for i, (name, phone, email) in enumerate(CUSTOMERS):
        c = Customer(full_name=name, phone=phone, email=email, created_at=_now() - timedelta(days=400 - i * 7))
        db.add(c)
        customers.append(c)
    db.flush()

    policies = []
    for i, (ci, code, days_left, status, premium, sum_insured, details) in enumerate(POLICIES):
        expiry = today + timedelta(days=days_left)
        term_days = 365 * details.get("term_years", 1) if code == "life" else 365
        p = Policy(
            policy_number=f"KOB-{PREFIX[code]}-{100201 + i * 37}",
            customer_id=customers[ci].id,
            product_id=products[code].id,
            start_date=expiry - timedelta(days=term_days),
            expiry_date=expiry,
            status=status,
            premium=Decimal(premium),
            sum_insured=Decimal(sum_insured),
            details=details,
        )
        db.add(p)
        policies.append(p)
    db.flush()

    for n, (pi, status, days_ago, desc, location, loss, extra) in enumerate(CLAIMS, start=1):
        pol = policies[pi]
        notified = _now() - timedelta(days=days_ago, hours=rng.randint(1, 8))
        incident = (notified - timedelta(days=rng.randint(0, 2))).date()
        claim = Claim(
            claim_number=f"KOB-CLM-{today.year}-{n:04d}",
            policy_id=pol.id,
            customer_id=pol.customer_id,
            incident_date=incident,
            incident_time=time(rng.randint(6, 21), rng.choice([0, 15, 30, 45])).strftime("%H:%M"),
            location=location,
            description=desc,
            estimated_loss=Decimal(loss),
            details=extra,
            status=status,
            notified_at=notified,
            assigned_officer_id=officer.id if status != "submitted" else None,
            created_at=notified,
        )
        db.add(claim)
        db.flush()
        prev = None
        for step, st in enumerate(STATUS_PATH[status]):
            db.add(
                ClaimEvent(
                    claim_id=claim.id,
                    from_status=prev,
                    to_status=st,
                    note=STATUS_NOTES.get(st, "Claim reported through the website assistant."),
                    actor_type="customer" if st == "submitted" else "staff",
                    staff_id=None if st == "submitted" else officer.id,
                    created_at=notified + timedelta(days=step * max(1, days_ago // 4)),
                )
            )
            prev = st

    db.flush()  # rates must be visible to the calculator
    for n, (name, phone, email, code, fields, status, days_ago) in enumerate(QUOTES, start=1):
        est = estimate_quote(db, products[code], parse_details(code, fields))
        estimate, breakdown = est.amount, est.as_breakdown()
        db.add(
            QuoteRequest(
                reference=f"Q-DEMO{n:02d}",
                kind="quote",
                product_id=products[code].id,
                visitor_type="prospect",
                full_name=name,
                phone=phone,
                email=email,
                details=fields,
                estimate=estimate,
                estimate_breakdown=breakdown,
                status=status,
                assigned_agent_id=agents[n % len(agents)].id if status != "new" else None,
                created_at=_now() - timedelta(days=days_ago, hours=rng.randint(1, 10)),
            )
        )

    db.flush()


def reset_demo_data(db: Session) -> None:
    clear_all(db)
    seed(db, demo=True)
    db.commit()


def clear_sample_data(db: Session) -> None:
    """Remove every customer, policy, claim, quote, chat and price. Keeps staff, website
    settings and products, AI keys, training and the audit log."""
    clear_all(db)
    seed(db, demo=False)
    db.commit()


if __name__ == "__main__":
    from app.db import SessionLocal

    with SessionLocal() as s:
        if "--demo" in sys.argv:
            reset_demo_data(s)
            print("Demo data loaded.")
        elif "--clear-sample-data" in sys.argv:
            clear_sample_data(s)
            print("Sample data removed. Staff, settings, AI keys and training were kept.")
        else:
            seed(s, demo=False)
            s.commit()
            print("Setup data checked.")
