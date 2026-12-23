"""Build small, valid text PDFs for tests (one list of lines per page)."""


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages: list[list[str]]) -> bytes:
    objects: list[bytes] = []
    n_pages = len(pages)
    # 1 catalog, 2 pages, 3 font, then (page, content) pairs
    kids = " ".join(f"{4 + i * 2} 0 R" for i in range(n_pages))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, lines in enumerate(pages):
        content_id = 5 + i * 2
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>".encode()
        )
        ops = ["BT", "/F1 11 Tf", "14 TL", "50 750 Td"]
        for line in lines:
            ops.append(f"({_esc(line)}) Tj T*")
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1")
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for num, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{num} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


# A short made-up motor policy used across tests.
MOTOR_POLICY = [
    [
        "SAMPLE MOTOR INSURANCE POLICY",
        "SECTION 1 WHAT IS COVERED",
        "We cover accidental damage to your vehicle, fire, theft of the vehicle,",
        "and flood, storm and other natural weather events.",
    ],
    [
        "SECTION 2 WHAT IS NOT COVERED",
        "We will not pay for wear and tear or mechanical breakdown.",
        "We will not pay for flood damage where the driver deliberately drove into deep water.",
        "We will not pay for damage outside Nigeria.",
        "We will not pay for personal belongings left in the vehicle.",
    ],
    [
        "SECTION 3 EXCESS",
        "The excess for Comprehensive cover is 10% of the claim, minimum N25,000.",
    ],
]

COMPANY_INFO = [
    [
        "ABOUT US",
        "Our head office is at 12 Sample Street, Lagos.",
        "Our customer care line is open Monday to Friday, 8am to 6pm.",
    ],
]


def add_document(db, pages=MOTOR_POLICY, title="Sample Motor Policy", product="motor", publish=True):
    """Upload a generated PDF through the real ingest path."""
    from app.ai.documents import ingest_pdf

    doc = ingest_pdf(db, make_pdf(pages), filename=f"{title}.pdf", title=title, product=product, user_id=None)
    if publish:
        doc.status = "published"
    db.commit()
    return doc
