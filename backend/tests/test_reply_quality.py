"""Reply clean-up, general insurance questions, and the 'nothing published' warning."""

from app.ai.agent import NO_ANSWER_MESSAGE, tidy_reply
from app.ai.prompt import CANT_SENTENCE, build_system_prompt
from tests.pdfgen import COMPANY_INFO, add_document

# The exact garbled reply the model once sent to a visitor (runs of no-break spaces and ellipses).
GARBLED = (
    "I can't\xa0\u2026\xa0\u2026\xa0..." + "\xa0..." * 26 + " \n\nI\xa0...\xa0...\n\n\n\n" + CANT_SENTENCE
)


def test_garbled_reply_becomes_the_plain_sentence():
    assert tidy_reply(GARBLED) == CANT_SENTENCE


def test_normal_replies_are_left_alone():
    text = "Yes. The Comprehensive plan covers flood damage (Policy Handbook, page 7).\n\nAnything else?"
    assert tidy_reply(text) == text
    # A single ellipsis in normal writing stays.
    assert tidy_reply("Let me check... yes, it does.") == "Let me check... yes, it does."


def test_real_answer_next_to_the_sentence_is_kept():
    text = ("Our working hours are Monday to Friday, 8am to 6pm. For the claim question: " + CANT_SENTENCE)
    assert tidy_reply(text) == text


def test_spacing_is_tidied():
    assert tidy_reply("Hello\xa0there.\n\n\n\nHow can I help?") == "Hello there.\n\nHow can I help?"
    assert tidy_reply("\xa0 ") == NO_ANSWER_MESSAGE


def test_prompt_allows_general_insurance_questions_but_not_guessing_our_terms(db):
    prompt = build_system_prompt(db)
    assert "General questions about insurance itself are different" in prompt
    assert "Never present general knowledge as what our products, prices or terms are" in prompt
    assert CANT_SENTENCE in prompt


def test_overview_warns_when_nothing_is_published(admin, db):
    r = admin.get("/staff/overview").json()
    assert (r["published_documents"], r["draft_documents"]) == (0, 0)
    add_document(db, publish=False)
    r = admin.get("/staff/overview").json()
    assert (r["published_documents"], r["draft_documents"]) == (0, 1)
    add_document(db, COMPANY_INFO, title="Published one", product=None, publish=True)
    assert admin.get("/staff/overview").json()["published_documents"] == 1
