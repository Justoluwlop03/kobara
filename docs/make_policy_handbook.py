"""Builds the Kobara Insurance policy handbook PDF.

Written for customers and for upload to Staff -> Train the bot, so:
  - every section heading is numbered and names its product ("4.5 Motor: what is not covered"),
    which keeps each passage the bot reads self-explanatory;
  - amounts are written as NGN (the standard PDF fonts have no naira sign);
  - all text is real, selectable text.
"""

import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT = sys.argv[1]

COMPANY = "Kobara Insurance"
ASSISTANT = "Kobi"
PHONE = "+234 800 000 0000"
HOURS = "Monday to Friday, 8am to 6pm (WAT)"
EMERGENCY = "112"
VERSION = "Version 1.0, December 2026"

NAVY = colors.HexColor("#0F2A4A")
GREEN = colors.HexColor("#12805C")
LIGHT = colors.HexColor("#EEF3F8")
GREY = colors.HexColor("#5B6B7D")

body = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14.5, spaceAfter=6, alignment=TA_LEFT)
small = ParagraphStyle("small", parent=body, fontSize=8.5, leading=12, textColor=GREY)
h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=18, leading=23, textColor=NAVY, spaceBefore=4, spaceAfter=10, keepWithNext=1)
h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=NAVY, spaceBefore=12, spaceAfter=5, keepWithNext=1)
cell = ParagraphStyle("cell", parent=body, fontSize=9, leading=12, spaceAfter=0)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)
note = ParagraphStyle("note", parent=body, backColor=LIGHT, borderPadding=(7, 8, 7, 8), spaceBefore=6, spaceAfter=12)

story: list = []


def H1(t):
    story.append(Paragraph(t, h1))


def H2(t):
    story.append(Paragraph(t, h2))


def P(t):
    story.append(Paragraph(t, body))


def NOTE(t):
    story.append(Paragraph(t, note))


def BUL(items):
    story.append(
        ListFlowable(
            [ListItem(Paragraph(i, body), leftIndent=14) for i in items],
            bulletType="bullet",
            start="-",
            leftIndent=14,
            bulletFontSize=9,
        )
    )


def TABLE(rows, widths):
    data = [[Paragraph(c, cellb) for c in rows[0]]] + [[Paragraph(c, cell) for c in r] for r in rows[1:]]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C9D3DE")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(KeepTogether([t, Spacer(1, 8)]))


# ---------------------------------------------------------------- cover
story += [
    Spacer(1, 55 * mm),
    Paragraph(COMPANY.upper(), ParagraphStyle("c0", parent=h1, fontSize=13, textColor=GREEN)),
    Paragraph("Policy Handbook", ParagraphStyle("c1", parent=h1, fontSize=34, leading=40)),
    Paragraph(
        "Motor, Health, Life, Home &amp; Business, and Gadgets &amp; Valuables insurance: what we cover, "
        "what we do not cover, and how to make a claim.",
        ParagraphStyle("c2", parent=body, fontSize=13, leading=19, textColor=GREY),
    ),
    Spacer(1, 12 * mm),
    Paragraph(VERSION, ParagraphStyle("c3", parent=body, fontName="Helvetica-Bold")),
    Spacer(1, 50 * mm),
    Paragraph(
        "This handbook explains our standard cover. Your policy schedule shows your own cover, sums insured, "
        "limits and excess. Where your schedule is different from this handbook, your schedule applies.",
        note,
    ),
    PageBreak(),
]

# ---------------------------------------------------------------- contents
H1("Contents")
TABLE(
    [
        ["No.", "Title"],
        ["1", "About us and how to reach us"],
        ["2", "Words with special meanings"],
        ["3", "General conditions for all policies"],
        ["4", "Motor Insurance"],
        ["5", "Health Insurance"],
        ["6", "Life Assurance"],
        ["7", "Home &amp; Business Insurance"],
        ["8", "Gadgets &amp; Valuables Insurance"],
        ["9", "Making a claim"],
        ["10", "Complaints"],
        ["11", "Your personal information"],
    ],
    [25, 145],
)
story.append(PageBreak())

# ---------------------------------------------------------------- 1
H1("1 About us and how to reach us")
H2("1.1 Who we are")
P(
    f"{COMPANY} provides motor, health, life, home, business and gadget insurance to individuals, families "
    "and businesses in Nigeria. This handbook, together with your proposal form and your policy schedule, "
    "makes up your contract with us."
)
H2("1.2 Contact details and working hours")
TABLE(
    [
        ["How", "Details"],
        ["Chat", f"Chat with {ASSISTANT}, our virtual assistant, on our website at any time, day or night. "
                 "Ask for a person at any point and a member of our team will join the chat during working hours."],
        ["Phone number", f"Call us on {PHONE} during working hours."],
        ["Working hours", HOURS + ". Our offices are closed on Nigerian public holidays."],
        ["Emergencies", f"If anyone is injured or in danger, call the emergency number {EMERGENCY} first. "
                        "Report the incident to us afterwards."],
    ],
    [35, 135],
)
H2(f"1.3 About {ASSISTANT}, our virtual assistant")
P(
    f"{ASSISTANT} is an automated assistant. It answers questions using this handbook and other documents "
    "we publish, and it can start a quote, a claim or a renewal for you. It cannot change your cover, "
    "promise that a claim will be paid, or make an exception to these terms. Only our staff can make "
    "decisions on claims and cover. If a question is not answered in our documents, the assistant will "
    "say so and connect you to our team."
)
H2("1.4 Staying safe from fraud")
P(f"{COMPANY} staff and {ASSISTANT} will never ask you for:")
BUL(
    [
        "your card PIN, card number or CVV;",
        "a one-time password (OTP) or token code;",
        "your internet banking or mobile banking password; or",
        "payment into a personal bank account.",
    ]
)
P(
    "We only take payment through the secure payment page linked from our website or chat. If anyone asks "
    f"you for the details above in our name, do not share them and call us on {PHONE}."
)

# ---------------------------------------------------------------- 2
H1("2 Words with special meanings")
P("These words have the same meaning wherever they appear in this handbook.")
TABLE(
    [
        ["Word", "Meaning"],
        ["We, us, our", COMPANY + "."],
        ["You, your", "The person or business named as the policyholder in the schedule."],
        ["Schedule", "The document that shows who and what is insured, the sums insured, the excess, "
                     "the period of insurance and the premium."],
        ["Period of insurance", "The dates shown in the schedule. Cover starts and ends at midnight on those dates."],
        ["Premium", "The amount you pay us for the insurance."],
        ["Sum insured", "The most we will pay for an item, a section or a policy, as shown in the schedule."],
        ["Excess", "The first part of a claim that you pay yourself. We take the excess off the amount we pay."],
        ["Market value", "The cost of replacing your property with one of the same make, model, age and "
                         "condition just before the loss."],
        ["Accident", "A sudden, unexpected and unintended event."],
        ["Forcible entry", "Entry by force and violence that leaves visible damage to doors, windows, "
                           "roofs, walls or locks."],
        ["Discharge voucher", "The form you sign to accept our claim settlement before we pay."],
        ["Network provider", "A hospital or clinic on our approved list for Health Insurance."],
    ],
    [40, 130],
)

# ---------------------------------------------------------------- 3
H1("3 General conditions for all policies")
P("These conditions apply to every policy in this handbook, together with the conditions in each product section.")
H2("3.1 Paying your premium")
P(
    "Cover starts only when we have received your premium in full, or your first instalment where instalments "
    "are allowed. We do not give cover on credit. You can pay by card, bank transfer or USSD through the secure "
    "payment page on our website or in the chat. We send a receipt and your schedule by email or in the chat "
    "once payment is confirmed."
)
P(
    "Health Insurance and Life Assurance can be paid monthly. Motor, Home &amp; Business and Gadgets &amp; "
    "Valuables are paid once a year, in full, before cover starts."
)
H2("3.2 Telling us the truth")
P(
    "You must answer every question on the proposal form honestly and fully, and tell us about any change "
    "that affects your cover during the period of insurance. Examples are a change of address, a new driver, "
    "a change in how a vehicle is used, a change of business activity, or leaving a property empty. If you "
    "give us wrong or incomplete information, we may change your premium or terms, reduce a claim payment, "
    "or cancel the policy. Where information was withheld on purpose, we may treat the policy as if it never "
    "existed and keep the premium."
)
H2("3.3 Cooling-off period")
P(
    "If you change your mind, you may cancel a new policy within 15 days of the start date and we will "
    "refund the full premium, as long as no claim has been made. The cooling-off period does not apply to renewals."
)
H2("3.4 Cancelling your policy")
P(
    "You can cancel at any time by telling us in the chat or by phone. After the cooling-off period we refund "
    "the premium for the unused part of the period of insurance, less an administration fee of NGN 5,000. "
    "There is no refund if a claim has been paid or is being considered in the current period of insurance. "
    "We may cancel your policy by giving you 15 days' notice in writing, for example because of fraud or "
    "non-payment, and we will refund the premium for the unused period unless fraud is involved."
)
H2("3.5 Renewing your policy")
P(
    "We remind you 30 days, 7 days and 1 day before your policy ends. The renewal premium and terms may be "
    "different from the year before, for example because of claims, inflation or changes in repair and "
    "medical costs. To keep your cover without a break, pay the renewal premium before the expiry date. "
    "For Motor, Home &amp; Business, Gadgets &amp; Valuables and Health Insurance there is no grace period: "
    "if the renewal is not paid by the expiry date, cover stops at midnight on that date. Life Assurance has "
    "its own grace period, explained in section 6.5."
)
H2("3.6 Looking after your property")
P(
    "You must take reasonable care to prevent loss, damage, accidents and injury, and keep your property in "
    "good condition. If loss or damage happens, you must do what you reasonably can to stop it getting worse."
)
H2("3.7 Fraud")
P(
    "If any claim is false, exaggerated or supported by false documents, we will not pay it, we may cancel "
    "the policy from the date of the fraud, and we may report the matter to the police."
)
H2("3.8 Other insurance")
P(
    "If the same loss is also covered by another insurer, we pay only our fair share of the claim. "
    "This does not apply to Life Assurance."
)
H2("3.9 Our right to recover costs")
P(
    "When we pay a claim, we may take legal action in your name against anyone responsible for the loss, "
    "to recover what we paid. You must help us and must not settle with that person without our agreement."
)
H2("3.10 Disputes and the law that applies")
P(
    "This policy is governed by the laws of the Federal Republic of Nigeria. If we cannot agree on the amount "
    "to pay for a claim we have accepted, the disagreement will be referred to arbitration in Nigeria under "
    "the Arbitration and Mediation Act 2023 before any court action. This does not affect your right to "
    "complain to the regulator (section 10)."
)
H2("3.11 Things no policy covers")
P("Unless a product section says otherwise, no policy in this handbook covers loss, damage, injury or liability caused by:")
BUL(
    [
        "war, invasion, acts of foreign enemies, civil war, rebellion, revolution or military or usurped power;",
        "terrorism, unless the schedule shows that terrorism cover has been added;",
        "nuclear radiation or radioactive contamination;",
        "confiscation, seizure or destruction by order of any government or public authority;",
        "your own deliberate or criminal act; or",
        "anything that happened before your cover started.",
    ]
)

# ---------------------------------------------------------------- 4 Motor
story.append(PageBreak())
H1("4 Motor Insurance")
H2("4.1 Motor: who this cover is for")
P(
    "Private cars, SUVs, buses and commercial vehicles registered in Nigeria. Third party insurance is "
    "compulsory for every vehicle used on Nigerian roads. You must carry proof of cover in the vehicle."
)
H2("4.2 Motor: levels of cover")
TABLE(
    [
        ["Cover", "Third Party Only", "Third Party, Fire &amp; Theft", "Comprehensive"],
        ["Injury to or death of other people", "Yes", "Yes", "Yes"],
        ["Damage to other people's property", "Up to NGN 3,000,000", "Up to NGN 3,000,000", "Up to NGN 3,000,000"],
        ["Your vehicle: fire", "No", "Yes", "Yes"],
        ["Your vehicle: theft or attempted theft", "No", "Yes", "Yes"],
        ["Your vehicle: accidental damage", "No", "No", "Yes"],
        ["Your vehicle: flood and storm damage", "No", "No", "Yes"],
        ["Windscreen and windows", "No", "No", "Up to NGN 300,000"],
        ["Towing after an accident", "No", "No", "Up to NGN 50,000"],
        ["Medical expenses, driver and passengers", "No", "No", "Up to NGN 250,000 per person"],
        ["Personal accident, named driver", "No", "No", "NGN 1,000,000"],
    ],
    [58, 36, 38, 38],
)
H2("4.3 Motor: what is covered")
P(
    "<b>Other people (all levels).</b> We cover your legal liability for injury to or death of other people, "
    "and for damage to their property, caused by your vehicle on a road in Nigeria. This applies to you and "
    "to anyone driving with your permission who holds a valid licence."
)
P(
    "<b>Fire and theft (Third Party, Fire &amp; Theft and Comprehensive).</b> We cover loss of or damage to "
    "your vehicle and its factory-fitted accessories caused by fire, lightning, explosion, theft or attempted theft."
)
P(
    "<b>Accidental damage (Comprehensive).</b> We cover accidental damage to your vehicle, including damage "
    "from collision, overturning, flood, storm, falling objects and malicious damage by other people. "
    "We pay to repair the vehicle at a workshop we approve, or, if repair is not economical, the market value "
    "of the vehicle (see 4.7)."
)
P(
    "<b>Windscreen (Comprehensive).</b> We pay to repair or replace broken glass in the windscreen, windows "
    "and sunroof, up to NGN 300,000 for each claim. No excess applies and a windscreen claim does not affect "
    "your no claim discount."
)
P(
    "<b>Medical expenses and personal accident (Comprehensive).</b> After an accident involving your vehicle "
    "we pay medical expenses of up to NGN 250,000 for each person injured in the vehicle. If the named driver "
    "dies or permanently loses a limb or sight in both eyes as a direct result of the accident within 12 "
    "months, we pay NGN 1,000,000."
)
H2("4.4 Motor: excess")
TABLE(
    [
        ["Type of claim", "Excess you pay"],
        ["Accidental damage to your vehicle", "10% of the claim, at least NGN 25,000"],
        ["Theft of the whole vehicle", "10% of the claim"],
        ["Fire damage", "NGN 25,000"],
        ["Windscreen and windows", "None"],
        ["Extra excess: driver under 25, or licence held for less than 2 years", "An extra NGN 25,000"],
        ["Claims for other people's injury or property", "None"],
    ],
    [95, 75],
)
H2("4.5 Motor: what is not covered")
BUL(
    [
        "Any claim while the vehicle is driven by someone without a valid driving licence, or by someone not "
        "allowed to drive it under the schedule.",
        "Any claim while the driver is under the influence of alcohol or drugs to a level that affects their driving.",
        "Use not allowed by the schedule, such as carrying passengers or goods for hire, ride-hailing or "
        "delivery work, unless the schedule shows commercial use.",
        "Racing, speed tests, rallies or driving on a track.",
        "Mechanical, electrical or electronic breakdown, wear and tear, rust, and damage to tyres caused by "
        "braking, punctures, cuts or bursts.",
        "Personal belongings, cash, phones or goods left in the vehicle. Gadgets can be insured under "
        "Gadgets &amp; Valuables Insurance (section 8).",
        "Theft when the keys were left in or on the vehicle, or the vehicle was left unlocked or with a window open.",
        "Loss of use, the cost of hiring another vehicle, or loss in the value of the vehicle after it is repaired.",
        "Damage caused by overloading the vehicle or carrying more passengers than it is designed for.",
        "Driving outside Nigeria.",
        "Damage caused by riot, strike or civil commotion, unless the schedule shows this extension.",
    ]
)
H2("4.6 Motor: your responsibilities")
BUL(
    [
        "Keep the vehicle roadworthy and its registration, licence and road papers valid.",
        "Report any accident, fire or theft to us within 7 days.",
        "Report theft or attempted theft to the police within 24 hours and to us within 48 hours.",
        "Do not admit blame, or offer or promise payment, to anyone after an accident.",
        "Do not start repairs before we inspect the damage, except emergency work up to NGN 100,000 needed to "
        "make the vehicle safe or to move it.",
        "Send us at once any letter, claim, summons or court papers you receive about the accident.",
    ]
)
H2("4.7 Motor: how we settle a claim")
P(
    "We choose whether to repair the vehicle, replace it, or pay cash. If the cost of repair is more than 60% "
    "of the market value, we treat the vehicle as a total loss and pay its market value at the time of loss, "
    "up to the sum insured, less the excess. Once we pay a total loss, the vehicle and its papers belong to us. "
    "If the vehicle is under a loan or lease, we pay the lender first."
)
H2("4.8 Motor: no claim discount")
P(
    "For each full year of Comprehensive cover without a claim, we reduce your next renewal premium by 10%, "
    "up to a maximum discount of 30%. One claim reduces your discount to nil at the next renewal. Windscreen "
    "claims and claims where another insured driver is found fully to blame and we recover our costs in full "
    "do not affect the discount."
)

# ---------------------------------------------------------------- 5 Health
story.append(PageBreak())
H1("5 Health Insurance")
H2("5.1 Health: who this cover is for")
P(
    "Individuals and families living in Nigeria. You can join from birth up to age 65 and renew each year "
    "for life. A family plan covers you, your spouse and up to four children under 21 (or under 25 if in "
    "full-time education)."
)
H2("5.2 Health: plans and annual limits")
P("All amounts are the most we pay for each covered person in one period of insurance.")
TABLE(
    [
        ["Benefit", "Essential", "Standard", "Premium"],
        ["Overall annual limit", "NGN 1,500,000", "NGN 5,000,000", "NGN 15,000,000"],
        ["GP and specialist consultations", "GP only", "Yes, by referral", "Yes, by referral"],
        ["Prescribed drugs", "Yes", "Yes", "Yes"],
        ["Laboratory tests and scans", "Basic tests", "Yes, incl. X-ray and ultrasound", "Yes, incl. CT and MRI"],
        ["Hospital admission", "General ward", "Semi-private room", "Private room"],
        ["Surgery", "Up to NGN 500,000", "Up to NGN 2,000,000", "Up to NGN 6,000,000"],
        ["Maternity (after waiting period)", "No", "Up to NGN 500,000", "Up to NGN 1,500,000"],
        ["Dental care", "No", "Up to NGN 100,000", "Up to NGN 250,000"],
        ["Eye care (test, lenses, frames)", "No", "Up to NGN 50,000", "Up to NGN 150,000"],
        ["Emergency ambulance", "Yes", "Yes", "Yes"],
        ["Chronic conditions (see 5.4)", "Up to NGN 150,000", "Up to NGN 400,000", "Up to NGN 1,000,000"],
    ],
    [55, 36, 40, 39],
)
H2("5.3 Health: how to use your cover")
BUL(
    [
        "Use a network provider and show your membership card or membership number. The hospital bills us directly.",
        "Your network hospital must get a pre-authorisation code from us before any admission, surgery, "
        "specialist referral, CT or MRI scan. Without this code we may not pay.",
        "In an emergency you may go to the nearest hospital, even if it is not a network provider. You or the "
        "hospital must tell us within 48 hours. We pay for emergency treatment at our network rates until "
        "you are stable enough to move to a network provider.",
        "If you pay a hospital yourself for covered treatment, send us the receipts, the medical report and "
        "the prescription within 30 days, and we will refund you at our network rates.",
    ]
)
H2("5.4 Health: waiting periods")
TABLE(
    [
        ["What", "Waiting period"],
        ["Treatment of injuries from an accident", "None. Covered from the start date."],
        ["Illness (general)", "Starts 30 days after the start date"],
        ["Chronic conditions you told us about, such as hypertension, diabetes or asthma", "Starts 12 months after the start date"],
        ["Maternity and childbirth", "Starts 12 months after the start date"],
        ["Planned (non-emergency) surgery", "Starts 6 months after the start date"],
    ],
    [110, 60],
)
P(
    "Waiting periods apply once, when a person first joins. If you renew before the expiry date, the time "
    "you have already served counts. If you renew late, waiting periods start again."
)
H2("5.5 Health: what is not covered")
BUL(
    [
        "Cosmetic or beauty treatment and surgery, unless needed to repair damage from an accident covered by the policy.",
        "Fertility tests and treatment, and contraception.",
        "Treatment outside Nigeria (abroad), including travel for treatment.",
        "Organ transplants.",
        "Experimental treatment or treatment not generally accepted by the medical profession in Nigeria.",
        "Injury you cause to yourself on purpose.",
        "Treatment for alcohol or drug misuse.",
        "Injury from professional sport or from dangerous activities such as motor racing or parachuting.",
        "Non-prescribed drugs, vitamins and supplements, and medical equipment for use at home.",
        "Chronic conditions you knew about but did not tell us about when you applied.",
        "Any amount above the plan limits in 5.2.",
    ]
)

# ---------------------------------------------------------------- 6 Life
story.append(PageBreak())
H1("6 Life Assurance")
H2("6.1 Life: who this cover is for")
P(
    "People aged 18 to 65 when cover starts. Cover must end by age 75. You choose the sum assured, from "
    "NGN 1,000,000 to NGN 100,000,000, and the term, from 5 to 30 years. Sums assured above NGN 20,000,000 "
    "need a medical examination, which we arrange and pay for."
)
H2("6.2 Life: what is covered")
P(
    "<b>Term Life.</b> If the life assured dies during the term, we pay the sum assured to the beneficiaries "
    "named in the schedule. If no beneficiary is named, we pay the estate."
)
P("You can add these benefits for an extra premium. They appear in your schedule if you have them.")
BUL(
    [
        "<b>Accidental Death Benefit:</b> pays a second sum assured, equal to the first, if death is caused by "
        "an accident and happens within 90 days of it.",
        "<b>Critical Illness Benefit:</b> pays 50% of the sum assured on the first diagnosis of cancer, heart "
        "attack, stroke, kidney failure needing regular dialysis, or a major organ transplant. The diagnosis "
        "must be made more than 90 days after the start date, and the life assured must survive for 30 days "
        "after it. The amount paid is taken off the death benefit.",
        "<b>Family Funeral Benefit:</b> pays NGN 500,000 within 48 hours of receiving the death certificate, "
        "to help with funeral costs. This amount is paid in addition to the sum assured.",
    ]
)
H2("6.3 Life: what is not covered")
BUL(
    [
        "Suicide within 12 months of the start date. In that case we refund the premiums paid.",
        "Death or illness caused by a medical condition you knew about and did not tell us about when you applied.",
        "Death while taking part in a criminal act.",
        "Death from war or active military service.",
    ]
)
H2("6.4 Life: no cash value")
P(
    "Term Life is protection only. It does not build up savings and has no cash or surrender value. "
    "If you stop paying, or cancel after the cooling-off period, you will not get money back."
)
H2("6.5 Life: grace period for premiums")
P(
    "If a monthly or annual Life Assurance premium is not paid on its due date, you have 30 days' grace to pay "
    "it. You stay covered during the grace period; if a claim arises in that time, we take the unpaid premium "
    "off the claim. If the premium is still unpaid after 30 days, the policy lapses and cover stops. You can ask "
    "to restart a lapsed policy within 12 months; we may ask for health information first."
)
H2("6.6 Life: questioning a policy")
P(
    "After a policy has been in force for 2 years, we will not refuse a death claim because of a mistake or "
    "omission on the application, unless it was fraudulent."
)
H2("6.7 Life: changing beneficiaries")
P("You may change your beneficiaries at any time by telling us in writing. The change takes effect when we confirm it.")

# ---------------------------------------------------------------- 7 Home & business
story.append(PageBreak())
H1("7 Home &amp; Business Insurance")
H2("7.1 Home and business: who this cover is for")
P(
    "Homeowners and tenants, and owners of shops, offices and small businesses with premises in Nigeria. "
    "Your schedule shows which sections you have."
)
H2("7.2 Home: what is covered")
P(
    "<b>Buildings</b> (for owners): the structure, permanent fixtures and fittings, fences, gates and "
    "boreholes. <b>Contents</b> (for owners and tenants): furniture, appliances, clothing and other household "
    "goods. We cover loss or damage caused by:"
)
BUL(
    [
        "fire, lightning and explosion;",
        "storm and flood;",
        "water escaping from burst pipes, tanks or plumbing;",
        "impact by a vehicle or animal, or by falling trees or aircraft;",
        "theft or attempted theft involving forcible entry; and",
        "riot, strike and malicious damage.",
    ]
)
P(
    "If your home cannot be lived in because of damage we cover, we also pay reasonable costs of similar "
    "temporary accommodation, up to 10% of the buildings sum insured (or of the contents sum insured, for tenants)."
)
H2("7.3 Business: what is covered")
TABLE(
    [
        ["Cover", "What it covers", "Standard limit"],
        ["Fire and special perils", "Buildings, stock, machinery and fittings against the events listed in 7.2", "Sum insured in schedule"],
        ["Burglary", "Theft of stock and contents after forcible entry into the premises", "Sum insured in schedule"],
        ["Money", "Cash in transit to or from the bank, and cash kept in a locked safe overnight",
         "NGN 2,000,000 per transit; NGN 1,000,000 in a safe"],
        ["Public liability", "Your legal liability for injury to visitors or damage to their property at your premises",
         "NGN 10,000,000 for any one event"],
        ["Business interruption (optional)", "Loss of gross profit after fire or other damage covered above",
         "Up to 6 months"],
    ],
    [38, 82, 50],
)
H2("7.4 Home and business: excess")
TABLE(
    [
        ["Claim", "Excess you pay"],
        ["Home claims, including burglary", "NGN 20,000"],
        ["Shop and office claims, including burglary", "NGN 50,000"],
        ["Flood claims (home or business)", "5% of the claim, at least the amounts above"],
        ["Public liability", "NGN 50,000"],
    ],
    [95, 75],
)
H2("7.5 Home and business: what is not covered")
BUL(
    [
        "Wear and tear, gradual deterioration, damp, mould, rot, termites, insects and vermin.",
        "Theft without forcible entry, or theft by your employees, tenants or members of your household. "
        "Businesses can buy separate fidelity guarantee cover for employee theft.",
        "Losses found only at a stock count with no clear cause.",
        "Electrical or mechanical breakdown of appliances and machinery.",
        "Property kept in the open, other than fixtures designed to be outside.",
        "Loss of or damage to data, software, or computer systems from cyber attacks or viruses.",
        "Theft, burst pipes and malicious damage while the home or premises has been empty for more than 30 days in a row.",
        "Cash and valuables at home above the limits in 7.6.",
        "Vehicles. These need Motor Insurance (section 4).",
    ]
)
H2("7.6 Home and business: limits and underinsurance")
BUL(
    [
        "Single item limit (home contents): the most we pay for any one item is 10% of the contents sum insured, "
        "unless the item is listed separately in the schedule.",
        "Jewellery, watches and other valuables (home contents): the most we pay in total is one third of the "
        "contents sum insured. For full cover, insure them under Gadgets &amp; Valuables Insurance.",
        "Cash at home: up to NGN 100,000.",
    ]
)
P(
    "Your sums insured must be enough to rebuild your buildings and replace all your contents as new. If, "
    "at the time of a loss, the sum insured is less than this full value, we will pay only the same share of "
    "the claim. For example, if your contents are worth NGN 4,000,000 but insured for NGN 2,000,000, we will "
    "pay half of each claim."
)
H2("7.7 Home and business: how we settle a claim")
P(
    "For buildings we pay the cost of repair or rebuilding. For contents and stock we repair or replace the "
    "item as new, except clothing and household linen, for which we take off an amount for wear and tear. "
    "We may pay cash instead of replacing. For stock we pay the cost price, not the selling price."
)

# ---------------------------------------------------------------- 8 Gadgets
story.append(PageBreak())
H1("8 Gadgets &amp; Valuables Insurance")
H2("8.1 Gadgets: what you can insure")
P(
    "Mobile phones, tablets, laptops, cameras, smart watches, generators, inverters and solar batteries, "
    "jewellery and watches. Each item must be listed in the schedule with its make, model and serial number "
    "(or, for jewellery, a valuation certificate no more than 2 years old)."
)
P(
    "When cover starts, phones, tablets, laptops, cameras and smart watches must be no more than 24 months "
    "old, and generators, inverters and solar batteries no more than 36 months old. You need the purchase "
    "receipt or other proof of ownership."
)
H2("8.2 Gadgets: what is covered")
BUL(
    [
        "Accidental damage, including cracked screens and damage from liquid.",
        "Theft involving force or violence, such as robbery, or theft after forcible entry into a building or a locked vehicle.",
        "Fire, lightning and explosion.",
    ]
)
P("Cover applies anywhere in Nigeria. Jewellery and watches are covered worldwide for trips of up to 30 days.")
H2("8.3 Gadgets: excess and claim limits")
TABLE(
    [
        ["Item", "Excess you pay"],
        ["Phones, tablets, laptops, cameras and smart watches", "10% of the claim, at least NGN 10,000"],
        ["Generators, inverters and solar batteries", "10% of the claim, at least NGN 20,000"],
        ["Jewellery and watches", "10% of the claim, at least NGN 25,000"],
    ],
    [95, 75],
)
P("You can make up to 2 claims for each insured item in one period of insurance.")
H2("8.4 Gadgets: what is not covered")
BUL(
    [
        "Lost or misplaced items: if you lose an item, or it cannot be found and there is no evidence of theft, it is not covered.",
        "Theft of an item left unattended in a public place.",
        "Theft from a car or other vehicle, unless the item was out of sight in a locked boot or glove box and the thief broke into the vehicle (forcible entry). This applies to phones, laptops and all other gadgets.",
        "Scratches, dents and other cosmetic damage that does not stop the item working.",
        "Breakdown or faults covered by the maker's warranty, and battery wear.",
        "Loss of data, software, apps, or the cost of restoring them.",
        "Damage from repairs by anyone we have not approved.",
        "Items used for hire or rental business.",
        "Generators and inverters damaged by wrong fuel, lack of oil, or power surges from the grid.",
    ]
)
H2("8.5 Gadgets: your responsibilities")
BUL(
    [
        "Report theft or robbery to the police within 24 hours and get a police report.",
        "For phones, block the SIM with your network and ask them to block the phone's IMEI after a theft.",
        "Report the loss or damage to us within 7 days.",
        "Keep the damaged item: we may need to see it.",
    ]
)
H2("8.6 Gadgets: how we settle a claim")
P(
    "We choose to repair the item, replace it with the same or a similar model of the same quality, or pay "
    "cash up to the sum insured for the item, less the excess. Once we replace an item or pay its full value, "
    "the damaged or recovered item belongs to us. For jewellery we pay up to the value on the valuation "
    "certificate shown in the schedule."
)

# ---------------------------------------------------------------- 9 Claims
story.append(PageBreak())
H1("9 Making a claim")
H2("9.1 Claims: how to report a claim")
P(
    f"You can report a claim at any time by chatting with {ASSISTANT} on our website, or by calling {PHONE} "
    f"({HOURS}). You will get a claim reference number straight away. If anyone is hurt or in danger, call "
    f"{EMERGENCY} first. Report claims as soon as you can, and within the time limits in each product section."
)
H2("9.2 Claims: what happens next")
TABLE(
    [
        ["Step", "What happens", "Our time limit"],
        ["Report", "You report the claim and get a reference number.", "Straight away"],
        ["Acknowledge", "A claims officer contacts you and tells you which documents we need.", "Within 2 working days"],
        ["Assess", "We review your documents. For larger or complex claims, we may inspect the damage or appoint an independent loss adjuster.",
         "As soon as possible"],
        ["Decide", "We tell you our decision and the amount we will pay, with reasons if we cannot pay all or part of the claim.",
         "Within 15 working days of receiving all documents"],
        ["Pay", "You sign the discharge voucher and we pay by bank transfer to the policyholder's account, or to the repairer or hospital.",
         "Within 7 working days of receiving the signed discharge voucher"],
    ],
    [25, 95, 50],
)
P("How long a claim takes: once we have all the documents, we decide within 15 working days, and we pay within 7 working days after you sign the discharge voucher. You can ask about the progress of your claim at any time in the chat, using your claim reference number.")
H2("9.3 Claims: documents we need")
TABLE(
    [
        ["Product", "Documents"],
        ["Motor", "Claim form; photos of the damage; driver's licence; vehicle licence and proof of ownership; "
                  "repair estimate; police report for theft or where anyone is injured; details of any other "
                  "vehicles and witnesses."],
        ["Health", "For refunds: hospital receipts, medical report and prescriptions, sent within 30 days of treatment."],
        ["Life", "Claim form; death certificate; medical report on the cause of death; police report if death was by "
                 "accident; valid ID and bank details of each beneficiary. For Critical Illness: specialist's report "
                 "confirming the diagnosis."],
        ["Home &amp; Business", "Claim form; photos; list of items lost or damaged with their value; receipts or proof "
                                "of ownership; repair estimates; police report for theft or malicious damage; fire "
                                "service report for fire."],
        ["Gadgets &amp; Valuables", "Claim form; proof of ownership; police report for theft; network provider's IMEI "
                                    "block confirmation for phones; the damaged item for inspection."],
    ],
    [38, 132],
)
P(
    "Please do not send card numbers, PINs, passwords or your BVN in the chat. We will never need them to process a claim."
)

# ---------------------------------------------------------------- 10 Complaints
H1("10 Complaints")
H2("10.1 Complaints: how to complain")
P(
    f"If you are not happy with our service, tell us in the chat or call {PHONE}. Ask for your complaint to "
    "be logged and you will get a reference. We acknowledge every complaint within 2 working days and send "
    "a final response within 15 working days. If we need longer, we will tell you why and when to expect an answer."
)
H2("10.2 Complaints: if you are still not satisfied")
P(
    "If you are not satisfied with our final response, or we have not replied within 15 working days, you can "
    "take your complaint to the National Insurance Commission (NAICOM), which regulates insurance companies in "
    "Nigeria. Complaining to us or to NAICOM does not affect your right to go to court."
)

# ---------------------------------------------------------------- 11 Data
H1("11 Your personal information")
H2("11.1 Privacy: how we use your information")
P(
    "We collect and use your personal information to give you quotes, issue and manage your policy, handle "
    "claims, prevent fraud and meet our legal duties. We handle it in line with the Nigeria Data Protection "
    "Act 2023. Health information is used only to manage your health cover or a claim, and only by staff who need it."
)
H2("11.2 Privacy: chats and our virtual assistant")
P(
    f"We keep a record of your chats with {ASSISTANT} and our staff, so we can help you, deal with claims and "
    f"complaints, and improve our service. {ASSISTANT} uses technology from service providers, which may "
    "process your messages outside Nigeria under the safeguards the law requires. We do not sell your information."
)
H2("11.3 Privacy: your rights")
P(
    "You can ask to see the personal information we hold about you, to correct it, or, where the law allows, "
    "to delete it or stop us using it. Contact us in the chat or by phone. If you are not satisfied with how we "
    "handle your information, you can complain to the Nigeria Data Protection Commission."
)


# ---------------------------------------------------------------- page furniture
def on_cover(canvas, doc):
    canvas.setFillColor(NAVY)
    canvas.rect(0, A4[1] - 18 * mm, A4[0], 18 * mm, stroke=0, fill=1)
    canvas.setFillColor(GREEN)
    canvas.rect(0, A4[1] - 20 * mm, A4[0], 2 * mm, stroke=0, fill=1)


def footer(canvas, doc):
    """Drawn after the page body, so text extraction reads headings before the footer."""
    if doc.page == 1:
        return
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#C9D3DE"))
    canvas.line(20 * mm, 15 * mm, A4[0] - 20 * mm, 15 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(GREY)
    canvas.drawString(20 * mm, 10 * mm, f"{COMPANY} Policy Handbook, {VERSION}")
    canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


class Doc(SimpleDocTemplate):
    def afterPage(self):
        footer(self.canv, self)


doc = Doc(
    OUT,
    pagesize=A4,
    leftMargin=20 * mm,
    rightMargin=20 * mm,
    topMargin=20 * mm,
    bottomMargin=22 * mm,
    title=f"{COMPANY} Policy Handbook",
    author=COMPANY,
    subject="Policy wording: Motor, Health, Life, Home & Business, Gadgets & Valuables",
)
doc.build(story, onFirstPage=on_cover)
print("wrote", OUT)
