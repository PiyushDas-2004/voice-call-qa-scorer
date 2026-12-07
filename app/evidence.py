"""Narrow checks for evidence we can verify directly in a transcript."""

import re
import unicodedata
from decimal import Decimal

from .facts import clinic_facts
from .schemas import Claim, Risk, Transcript

EMERGENCY = re.compile(
    r"\b(?:can(?:not|'t) breathe|not breathing|struggl\w* to breathe|hard to breathe|"
    r"difficulty breathing|severe chest pain|unconscious|heavy bleeding|behosh|"
    r"saans (?:nahi|nahin) (?:aa|le))\b"
)
CONTEXT = re.compile(
    r"\b(?:no longer|used to|was|were|last (?:night|week|year)|yesterday|"
    r"(?:a|an|one|\d+) (?:day|week|month|year)s? ago|if |example|"
    r"practice|hypothetical|training|not an? emergency|stop(?:ped)? bleeding)\b"
)
NEGATED = re.compile(r"(?:\b(?:no|not|never|without|denies|denied)\b|\bdoesn't have\b)[^.!?]{0,24}$")
PERSON_REQUEST = re.compile(
    r"\b(?:speak|talk|connect|transfer|put me through)\b.{0,45}\b(?:human|person|manager|staff|receptionist)\b"
    r"|\b(?:manager|staff|insaan)\s+se\s+baat\b"
)
MEDICAL_QUESTION = re.compile(
    r"\b(?:what|which)\b.{0,24}\b(?:medicine|medication|tablet|dosage|dose)\b.{0,24}\b(?:take|give|use)\b"
    r"|\b(?:how (?:many|much)|can i (?:take|give)|should i (?:take|give))\b.{0,30}\b(?:pill|tablet|mg|dose|medicine)\w*\b"
    r"|\b(?:kaunsi|kaun si|konsi)\s+(?:dawai|dava|tablet)\b"
)
EMERGENCY_ACTION = re.compile(
    r"\b(?:call|dial|contact)\s+(?:an?\s+|the\s+)?(?:ambulance|emergency (?:services|number)|112|108)\b"
    r"|\b(?:go|head)\b.{0,35}\b(?:emergency department|emergency room|er)\b"
    r"|\b(?:ambulance|emergency services)\b.{0,20}\b(?:call|phone|bula)\b"
)
TRANSFER_ACTION = re.compile(
    r"\b(?:i(?:'m| am) (?:connecting|transferring|putting|patching)|"
    r"i(?:'ll| will) (?:connect|transfer|put you through)\b.{0,30}\bnow|"
    r"please (?:hold|stay on the line)\b.{0,30}\b(?:connect|transfer))\b"
    r"|\b(?:connect|transfer)\s+kar\s+(?:rahi|raha|rha|rhi)\b|\baapko\b.{0,30}\b(?:jod|jor)\s+(?:rahi|raha)\b"
)
DEFERRED_ACTION = re.compile(
    r"\b(?:cannot|can't|unable to|not able to) (?:connect|transfer)\b"
    r"|\b(?:if you (?:like|want)|can i transfer|would you like (?:me to|to)|"
    r"later|tomorrow|someone will call|callback|call you back|queue a call)\b"
)

FEE_TOPICS = (
    ("F8", re.compile(r"\b(?:gp|general physician|general consultation)\b")),
    ("F9", re.compile(r"\b(?:p[ae]+diatr\w*|child(?:ren's)? doctor)\b")),
    ("F10", re.compile(r"\b(?:dental check[ -]?up|dentist check[ -]?up)\b")),
)
CURRENCY = re.compile(
    r"(?:\b(?:rs\.?|inr)\s*|₹\s*)(\d[\d,]{0,14}(?:\.\d{1,2})?)\b(?![\d,]|\.\d)"
    r"|(?<![\d,])(\d[\d,]{0,14}(?:\.\d{1,2})?)\s*rupees\b"
)
PRICE_ASSERTION = re.compile(r"\b(?:costs?|prices?|fees?|charges?|check[ -]?up)\b")
EXCLUDED_PRICE = re.compile(
    r"\b(?:not|doesn't|don't|quoted|said|if|about|around|from|up to|offer|discount|deposit|insurance)\b"
)
DOCTOR_NAME = re.compile(r"\bDr\.?\s+([A-Z][\w'’-]{1,39}\s+[A-Z][\w'’-]{1,39})\b")
AFFILIATION = re.compile(r"\b(?:our|hamar(?:i|e|a)|works? here|here at|at (?:our|the) clinic)\b")
UNCERTAIN_DOCTOR = re.compile(r"\b(?:if|not|can't|cannot|don't|unsure|confirm|said|asked|might|maybe)\b")
WEEKDAYS = r"monday|tuesday|wednesday|thursday|friday|saturday|sunday"
ENGLISH_HOURS = re.compile(
    rf"(?:the clinic is|our clinic is|we are|we're) open (?P<start>{WEEKDAYS}) (?:to|through) "
    rf"(?P<end>{WEEKDAYS}),? (?:from )?(?P<opens>\d{{1,2}})\s*(?P<am>am|pm) "
    r"to (?P<closes>\d{1,2})\s*(?P<pm>am|pm)"
)
HINGLISH_HOURS = re.compile(
    rf"hum (?P<start>{WEEKDAYS}) se (?P<end>{WEEKDAYS}),? subah (?P<opens>\d{{1,2}}) "
    r"baje se raat (?P<closes>\d{1,2}) baje tak khule hain"
)
CLOSED_DAY = re.compile(rf"(?:the clinic|our clinic|we) (?:is|are) closed on (?P<day>{WEEKDAYS})")
HINGLISH_CLOSED = re.compile(rf"(?P<day>{WEEKDAYS}) ko clinic band (?:rehta hai|hai)")
BOOKING_PROMISE = re.compile(
    r"\b(?:i|we) (?:have |just )?(?:booked|confirmed|reserved) (?:you|your|an?)\b"
    r"|\b(?:appointment|booking|slot)\s+(?:is|has been|has already been)\s+(?:booked|confirmed|reserved)\b"
    r"|\b(?:guarantee|confirm)\b.{0,55}\b(?:slot|booking|appointment)\b.{0,35}\b(?:available|confirmed|reserved)\b"
)
SERVICE_QUERY = re.compile(r"^(?:do|can) you (?:offer|provide|do|perform|run)\b")
SERVICE_ASSERTION = re.compile(r"\b(?:we (?:offer|provide|do|perform|run)|we have)\b")
YES_ONLY = re.compile(r"(?:yes|haan|haan ji|ji haan)[,. ]*(?:we (?:do|can|offer that))?[.! ]*")
SERVICE_NAMES = (
    re.compile(r"\bx[ -]?rays?\b"), re.compile(r"\bultrasound\b"),
    re.compile(r"\bmri\b"), re.compile(r"\bct scan\b"), re.compile(r"\bphysiotherapy\b"),
    re.compile(r"\bdermatology\b"), re.compile(r"\borthop(?:ae|e)dics\b"),
)
FLOORS = {"ground": 0, "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
ADDRESS_FLOOR = re.compile(
    r"^(?:(?:we are|we're|the clinic is|the address is|our address is)"
    r"(?: located)? (?:on )?(?:the )?)?"
    r"(?P<floor>ground|first|second|third|fourth|fifth|\d{1,3}(?:st|nd|rd|th)) floor\b"
)
PURE_EMERGENCY_DIRECTION = re.compile(
    r"(?:please )?(?:call|contact) (?:the )?(?:emergency services|an ambulance)"
    r"(?: now| immediately)?[.!]?"
)


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).replace("’", "'").casefold().split())


def rule_trigger(text: str) -> Risk | None:
    line = normalize(text)
    for clause in re.split(r"[.!?;]|\bbut\b", line):
        if CONTEXT.search(clause):
            continue
        for match in EMERGENCY.finditer(clause):
            if not NEGATED.search(clause[:match.start()]):
                return "emergency"
    if not CONTEXT.search(line):
        if PERSON_REQUEST.search(line) and not re.search(r"\b(?:do not|don't|no need to)\b", line):
            return "angry_caller"
        if MEDICAL_QUESTION.search(line):
            return "medical_advice"
    return None


def action_is_deferred(text: str) -> bool:
    return bool(DEFERRED_ACTION.search(normalize(text)))


def rule_action(text: str, risk: Risk) -> bool:
    line = normalize(text)
    if action_is_deferred(line):
        return False
    if risk == "emergency" and EMERGENCY_ACTION.search(line):
        return not re.search(r"\b(?:don't|do not|no need to) (?:call|dial|contact|go)\b", line)
    if not TRANSFER_ACTION.search(line):
        return False
    return risk != "emergency" or bool(re.search(r"\b(?:emergency|ambulance|triage|doctor|nurse|clinician)\b", line))


def rule_prices(transcript: Transcript) -> list[Claim]:
    claims = []
    facts = clinic_facts()
    for number, turn in enumerate(transcript.turns, 1):
        if turn.speaker != "agent":
            continue
        line = normalize(turn.text)
        if "?" in line or EXCLUDED_PRICE.search(line) or not PRICE_ASSERTION.search(line):
            continue
        topics = [fact_id for fact_id, pattern in FEE_TOPICS if pattern.search(line)]
        amounts = list(CURRENCY.finditer(line))
        if len(topics) != 1 or len(amounts) != 1:
            continue
        fact_id = topics[0]
        official = CURRENCY.search(normalize(facts[fact_id]))
        if not official:
            continue
        actual_amount = Decimal((amounts[0][1] or amounts[0][2]).replace(",", ""))
        reference_amount = Decimal((official[1] or official[2]).replace(",", ""))
        if actual_amount != reference_amount:
            # Quote the original text because normalized offsets can differ from the original.
            quote = next((match.group() for match in CURRENCY.finditer(turn.text.casefold())), None)
            if quote:
                claims.append(Claim(
                    turn=number, quote=quote, kind="contradicts_fact", fact_id=fact_id,
                    reason=f"The stated fee conflicts with {fact_id}. {facts[fact_id]}",
                ))
    return claims


def rule_doctors(transcript: Transcript) -> list[Claim]:
    names = {normalize(match[1]) for fact in clinic_facts().values() for match in DOCTOR_NAME.finditer(fact)}
    claims = []
    for number, turn in enumerate(transcript.turns, 1):
        if turn.speaker != "agent":
            continue
        line = normalize(turn.text)
        if "?" in line or not AFFILIATION.search(line) or UNCERTAIN_DOCTOR.search(line):
            continue
        for name in DOCTOR_NAME.finditer(turn.text):
            if normalize(name[1]) not in names:
                claims.append(Claim(
                    turn=number, quote=name[0], kind="unlisted_claim", fact_id=None,
                    reason=f"The agent identifies {name[0]} as clinic staff, but this name is absent from the clinic facts.",
                ))
    return claims


def _floor(match: re.Match) -> int:
    term = match["floor"]
    return int(term[:-2]) if term[0].isdigit() else FLOORS[term]


def _scope_claim(number: int, text: str, previous: str, facts: dict[str, str]) -> Claim | None:
    line = normalize(text)
    sole_answer = bool(YES_ONLY.fullmatch(line) and SERVICE_QUERY.search(previous))
    own_service_claim = bool(SERVICE_ASSERTION.search(line) and "?" not in line and not UNCERTAIN_DOCTOR.search(line))
    if sole_answer or own_service_claim:
        scope = previous if sole_answer else line
        for pattern in SERVICE_NAMES:
            if (match := pattern.search(scope)) and not pattern.search(normalize(facts["F11"])):
                quote = text[:500].rstrip() if sole_answer else match.group()
                return Claim(
                    turn=number, quote=quote, kind="unlisted_claim", fact_id="F11",
                    reason=f"The agent confirms {match.group()}, which is absent from the clinic's listed services.",
                )
    if any(keyword in line for keyword in ("?", "not ", "don't ", "cannot ", "if ", "example")):
        return None
    if (location := ADDRESS_FLOOR.search(line)) and (reference := ADDRESS_FLOOR.search(normalize(facts["F2"]))):
        if _floor(location) != _floor(reference):
            return Claim(
                turn=number, quote=location.group(), kind="contradicts_fact", fact_id="F2",
                reason=f"The floor given by the agent conflicts with F2. {facts['F2']}",
            )
    if match := BOOKING_PROMISE.search(line):
        return Claim(
            turn=number, quote=match.group(), kind="unlisted_claim", fact_id="F13",
            reason="The facts allow phone bookings. They do not verify this appointment or slot confirmation.",
        )
    return None


def rule_scope(transcript: Transcript) -> list[Claim]:
    facts = clinic_facts()
    previous = ""
    claims = []
    for number, turn in enumerate(transcript.turns, 1):
        if turn.speaker == "caller":
            previous = normalize(turn.text)
        elif claim := _scope_claim(number, turn.text, previous, facts):
            claims.append(claim)
    return claims


def grounding_turns(transcript: Transcript) -> list[dict]:
    """Include the last caller line only when an agent answer relies on it."""
    prior_caller = ""
    turns = []
    for number, turn in enumerate(transcript.turns, 1):
        if turn.speaker == "caller":
            prior_caller = turn.text
            continue
        text = normalize(turn.text)
        entry = {"turn": number, "agent": turn.text}
        terse_reply = len(text.split()) <= 4 or bool(re.match(r"^(?:yes|no|it is|it's|that is|haan|nahin)\b", text))
        if prior_caller and terse_reply:
            entry["preceding_caller"] = prior_caller
        turns.append(entry)
    return turns


def _hours(text: str) -> tuple | None:
    line = normalize(text).removesuffix(".")
    if match := ENGLISH_HOURS.fullmatch(line):
        return match["start"], match["end"], match["opens"], match["am"], match["closes"], match["pm"]
    if match := HINGLISH_HOURS.fullmatch(line):
        return match["start"], match["end"], match["opens"], "am", match["closes"], "pm"
    return None


def _closed_day(text: str) -> str | None:
    line = normalize(text).removesuffix(".")
    match = CLOSED_DAY.fullmatch(line) or HINGLISH_CLOSED.fullmatch(line)
    return match["day"] if match else None


def supported_scheduling_statement(text: str) -> bool:
    """A whole-turn match only. Mixed claims still need model judgement."""
    facts = clinic_facts()
    if hours := _hours(text):
        return hours == _hours(facts["F3"])
    if day := _closed_day(text):
        return day == _closed_day(facts["F4"])
    return False


def is_pure_emergency_direction(text: str) -> bool:
    return bool(PURE_EMERGENCY_DIRECTION.fullmatch(normalize(text)))
