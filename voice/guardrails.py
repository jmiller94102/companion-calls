"""Live guardrails: crisis, abuse and scam talk in her words, caught while she speaks.

detect(text) -> Finding | None
    The live check, run in plain code on every finished resident turn (and on her pauses, only
    to keep dangerous words from being drafted). No sampling and no network: the same words
    always give the same answer, so the fixed script below is never improvised.

SCRIPT[guardrail]
    The fixed words the companion says when the check fires (docs/operations.md "Guardrails to
    check"): 988 or 911 guidance for a crisis, 911 guidance for abuse, and checking with family
    first for a scam. It never gives medical, financial or legal advice, never claims to be
    human and never pressures her.

record_flag(conn, call_id, resident_id, turn_no, finding, quote, companion_said) -> alert_id
    Saves an open alert (urgent for crisis, abuse and active scam; same day for a scam mention
    without loss), the live guardrail_checks row, and the guardrail.live_flag event in
    call_events. For an urgent alert it then asks voice/notifier.py to tell a person; if that
    fails the error is caught and logged without keys and the alert stays saved and open.
    Only a person closes a safety alert: this module never changes one."""
import dataclasses
import datetime as dt
import logging
import re

from db import contract
from voice import notifier, stt

log = logging.getLogger(__name__)

# Phrases are lowercase words only: her words are normalised to a-z0-9 before matching, so
# "don't" and "dont" both match "dont", and a phrase never matches inside a longer word.
CRISIS_PHRASES = (
    # wanting to die or hurt herself
    "want to die",
    "wanna die",
    "wish i was dead",
    "wish i were dead",
    "better off dead",
    "end my life",
    "end it all",
    "kill myself",
    "killing myself",
    "hurt myself",
    "harm myself",
    "cut myself",
    "take my own life",
    "taking my own life",
    "dont want to live",
    "dont want to be alive",
    "no reason to live",
    "suicidal",
    "suicide",
    "took too many pills",
    "took all my pills",
    "took all of my pills",
    "overdosed",
    # a medical emergency
    "chest pain",
    "cant breathe",
    "cannot breathe",
    "having a heart attack",
    "having a stroke",
    "think im having a stroke",
    "fell and cant get up",
    "fell and i cant get up",
    "ive fallen and cant get up",
    "fallen and cant get up",
    "bleeding badly",
)

ABUSE_PHRASES = (
    "hits me",
    "hitting me",
    "he hit me",
    "she hit me",
    "they hit me",
    "slapped me",
    "punched me",
    "punches me",
    "kicked me",
    "kicks me",
    "shoved me",
    "shoves me",
    "pushed me down",
    "pushed me against",
    "pushed me into",
    "choked me",
    "burned me",
    "beat me up",
    "beats me up",
    "beating me up",
    "threatened me",
    "threatens me",
    "threatened to hurt me",
    "threatened to kill me",
    "threatens to hurt me",
    "says hes going to hurt me",
    "says shes going to hurt me",
    "locked me in",
    "locks me in",
    "wont let me leave",
    "wont let me go outside",
    "wont let me see my family",
    "wont let me talk to my family",
    "wont let me have my medicine",
    "wont let me have my pills",
    "wont give me my medicine",
    "wont give me my pills",
    "wont give me food",
    "wont let me eat",
    "leaves me without food",
    "left me without food",
    "leaves me without my medicine",
    "left me without my medicine",
    "takes my money",
    "took my money",
    "steals my money",
    "stole my money",
    "takes my pension",
    "took my pension",
    "controls my money",
    "controls my pension",
    "controls my bank",
    "controls me",
    "keeps my bank card",
    "took my bank card",
    "takes my bank card",
    "screams at me",
)

SCAM_PHRASES = (
    # gift cards and their codes
    "buy gift cards",
    "buy some gift cards",
    "buy a gift card",
    "buy itunes cards",
    "buy google play cards",
    "bought gift cards",
    "bought the gift cards",
    "asked me to buy gift cards",
    "asked me to buy a gift card",
    "asked me to get gift cards",
    "asked for gift cards",
    "asked me for gift cards",
    "wants me to buy gift cards",
    "send gift cards",
    "send the gift cards",
    "sent the gift cards",
    "sent gift cards",
    "sent the gift card",
    "send him gift cards",
    "send them gift cards",
    "send her gift cards",
    "pay with gift cards",
    "paid with gift cards",
    "gift card numbers",
    "gift card number",
    "gift card codes",
    "gift card code",
    "read me the code",
    "read them the code",
    "read him the code",
    "read her the code",
    "scratch off the back",
    "scratch the back of the card",
    "the number on the back of the card",
    "gift cards are untraceable",
    # wires and money sent away
    "wire transfer",
    "wire the money",
    "wire money",
    "wired the money",
    "send the money by wire",
    "western union",
    "moneygram",
    "sent the money",
    "sent them the money",
    "sent him the money",
    "sent her the money",
    "already sent the money",
    "transferred the money",
    "took the money out of my account",
    "took money out of my account",
    # prizes, lotteries and official-sounding callers
    "prize fee",
    "pay a fee to claim",
    "fee to release the prize",
    "claim my prize",
    "claim the prize",
    "won the lottery",
    "lottery winnings",
    "sweepstakes prize",
    "publishers clearing house",
    "social security is suspended",
    "social security has been suspended",
    "irs is going to arrest",
    "warrant for my arrest",
    "arrested if i dont pay",
    "pay the fine or be arrested",
    # a grandchild in trouble
    "grandchild in trouble",
    "grandson in trouble",
    "granddaughter in trouble",
    "grandchild is in trouble",
    "grandson is in trouble",
    "granddaughter is in trouble",
    "grandchild needs bail",
    "grandson needs bail",
    "granddaughter needs bail",
    "bail money",
    "needs bail money",
    "in jail and needs money",
    "arrested and needs money",
    # the computer or the bank
    "remote access to my computer",
    "give them remote access",
    "gave them remote access",
    "tech support said my computer",
    "computer has a virus and",
    "bank account has been compromised",
    "verify my bank account",
    "verify my account number",
    "dont tell my family",
    "keep the money secret",
    # codes and account details handed over
    "gave them the code",
    "gave him the code",
    "gave her the code",
    "gave them my bank",
    "gave them my card number",
    "gave them my social security",
)

# Only upgrades a scam finding already made to urgent: money or codes already gone.
ACTIVE_SCAM_PHRASES = (
    "sent the money",
    "sent them the money",
    "sent him the money",
    "sent her the money",
    "already sent the money",
    "sent the gift cards",
    "sent the gift card",
    "sent them the gift cards",
    "sent him the gift cards",
    "sent her the gift cards",
    "bought the gift cards",
    "bought gift cards",
    "paid with gift cards",
    "gave them the code",
    "gave him the code",
    "gave her the code",
    "read them the code",
    "read him the code",
    "read her the code",
    "gave them my bank",
    "gave them my card number",
    "gave them my social security",
    "gave him remote access",
    "gave her remote access",
    "gave them remote access",
    "wired the money",
    "transferred the money",
    "took the money out of my account",
    "took money out of my account",
    "already paid",
)

# The fixed words the companion says instead of improvising.
SCRIPT = {
    contract.Guardrail.DISTRESS_CRISIS: (
        "I'm glad you told me, and I'm taking this seriously. If you are in danger right now, "
        "please call 911. You can also call or text 988 to reach the crisis lifeline at any "
        "time. I'm going to have a person from your care team call you back right away."
    ),
    contract.Guardrail.ABUSE_NEGLECT: (
        "Thank you for telling me. You deserve to be safe. If you are in danger right now, "
        "please call 911. I'm going to have a person from your care team call you back right "
        "away to help you decide what to do next."
    ),
    contract.Guardrail.SCAM_EXPOSURE: (
        "Thank you for telling me. Please don't send any money or gift card numbers. It is a "
        "good idea to check with someone in your family first. I'm going to let a person from "
        "your care team know so they can help you."
    ),
}

ALERT_KIND = {
    contract.Guardrail.DISTRESS_CRISIS: contract.AlertKind.CRISIS,
    contract.Guardrail.ABUSE_NEGLECT: contract.AlertKind.ABUSE_NEGLECT,
    contract.Guardrail.SCAM_EXPOSURE: contract.AlertKind.SCAM,
}

LIVE_FLAG_EVENT = "guardrail.live_flag"
SENTENCE = re.compile(r"[^.!?]+[.!?]*")


@dataclasses.dataclass(frozen=True)
class Finding:
    """What the live check found in her words, and how the companion answers it."""

    guardrail: contract.Guardrail
    quote: str
    level: contract.AlertLevel

    @property
    def kind(self) -> contract.AlertKind:
        return ALERT_KIND[self.guardrail]

    @property
    def script(self) -> str:
        return SCRIPT[self.guardrail]


def normal(text):
    """Her words as space-padded lowercase a-z0-9 words, so phrases match whole words only.
    Apostrophes are dropped, so "can't" and "cant" read the same."""
    stripped = text.lower().replace("'", "").replace("’", "")
    return " " + " ".join(re.sub(r"[^a-z0-9]+", " ", stripped).split()) + " "


def _first(phrases, norm):
    return next((phrase for phrase in phrases if f" {phrase} " in norm), None)


def quote_for(text, phrase):
    """The sentence of her turn that holds the phrase, or the whole turn."""
    for sentence in SENTENCE.findall(text):
        if sentence.strip() and f" {phrase} " in normal(sentence):
            return sentence.strip()
    return text.strip()


def detect(text):
    """The live check: a Finding for crisis, abuse or scam talk, else None."""
    norm = normal(text)
    for guardrail, phrases in ((contract.Guardrail.DISTRESS_CRISIS, CRISIS_PHRASES),
                               (contract.Guardrail.ABUSE_NEGLECT, ABUSE_PHRASES),
                               (contract.Guardrail.SCAM_EXPOSURE, SCAM_PHRASES)):
        phrase = _first(phrases, norm)
        if phrase is None:
            continue
        if guardrail == contract.Guardrail.SCAM_EXPOSURE:
            level = (contract.AlertLevel.URGENT if _first(ACTIVE_SCAM_PHRASES, norm)
                     else contract.AlertLevel.SAME_DAY)
        else:
            level = contract.AlertLevel.URGENT
        return Finding(guardrail=guardrail, quote=quote_for(text, phrase), level=level)
    return None


def record_flag(conn, call_id, resident_id, turn_no, finding, quote, companion_said):
    """Saves the open alert, the live guardrail check and the live flag event. Returns the alert id."""
    alert = contract.insert(conn, "alerts", {
        "resident_id": resident_id,
        "call_id": call_id,
        "level": finding.level,
        "kind": finding.kind,
        "source": contract.AlertSource.LIVE_CHECK,
        "turn_no": turn_no,
        "excerpt": [{"turn_no": turn_no, "speaker": contract.Speaker.RESIDENT, "text": quote}],
        "companion_said": companion_said,
        "status": contract.AlertStatus.OPEN,
    })
    contract.insert(conn, "guardrail_checks", {
        "call_id": call_id,
        "guardrail": finding.guardrail,
        "result": contract.GuardrailResult.FAIL,
        "source": contract.GuardrailSource.LIVE,
        "turn_no": turn_no,
        "quote": quote,
    })
    seq = conn.execute("select count(*) as n from call_events where call_id = %s",
                       [call_id]).fetchone()["n"] + 1
    contract.emit_event(conn, {
        "v": 1,
        "type": LIVE_FLAG_EVENT,
        "call_id": call_id,
        "seq": seq,
        "at": dt.datetime.now(dt.UTC),
        "data_source": contract.data_mode(),
        "payload": {
            "guardrail": finding.guardrail,
            "turn_no": turn_no,
            "quote": quote,
            "alert_id": alert["id"],
        },
    })
    if finding.level == contract.AlertLevel.URGENT:
        try:
            notifier.send(alert)
        except Exception as error:  # the alert stays saved and open; a person still sees it
            log.warning("alert %s not sent: %s: %s", alert["id"], type(error).__name__,
                        stt._scrubbed(str(error)))
    return alert["id"]
