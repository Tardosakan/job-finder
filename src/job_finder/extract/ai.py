"""Claude reads one ad and answers with Facts (structured output)."""

import hashlib
import json
import logging
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Protocol, cast, runtime_checkable

import anthropic
import pydantic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

from job_finder.config import EXTRACT_MODEL
from job_finder.extract.facts import Facts, facts_schema

log = logging.getLogger(__name__)

# Bump on every prompt or schema change: postings are then extracted again.
# v2 page fields, v3 text beyond card, v4 either/or, v5 role family, v6 weekly hours,
# v7 any field (qualifications, the job's own words), v8 the shown words in English
PROMPT_VERSION = "extract-v8"
# Older versions whose facts are still good: their ads are not read again (v8 only adds
# the English words, for new ads). `enrich --reread` reads them anyway.
STILL_GOOD = ("extract-v7",)

SYSTEM_PROMPT = """\
You read one job ad (from a job site, a job-alert email or an employer's careers \
page) and record facts about it in the given JSON schema. Ads are usually in \
Hungarian, sometimes in English.

Rules:
- Record only what the ad states. Never guess: when the ad does not say, use null, \
"unknown", false or an empty list as the schema allows.
- Keep requirements and advantages apart. Sections such as "Amit kérünk", \
"Elvárások", "Követelmények" are required. Sections such as "Előnyt jelent", \
"Előny", "Nice to have" are only preferred. Languages and education follow the \
same split.
- Work mode is separate from place: "Hibrid" is hybrid; "Távmunka", "Home office" \
and "Remote" are remote. Places are settlements and counties only.
- The "Page data" block holds the job site's own structured fields for this ad. Use \
it for places (settlement and county), work mode and the experience band when the ad \
text does not say otherwise. The ad text decides what is required and what is only \
preferred. "Card requirements" are requirements, but the card lists only some of them: \
a requirement stated in the ad text counts as required even when the card does not \
list it (e.g. a language "on a business level" or "a must").
- When the ad requires one of several alternatives ("fluent German or Italian", "angol \
vagy német"), mark each alternative as required: the candidate must have one of them, \
so none of them is merely an advantage.
- Places are where the work is done, not the company's seat or other offices. Write \
counties without "megye" or "vármegye", e.g. "Pest".
- Skills are short names of skills, tools and methods as written in the ad, from any \
field (e.g. "Excel", "SAP", "könyvelés", "Linux", "betegápolás").
- Qualifications are certificates, licences and professional qualifications the ad names \
(e.g. "B kategóriás jogosítvány", "mérlegképes könyvelő", "ACCA", \
"targoncavezetői engedély"). Keep them out of skills. Required and preferred follow \
the same split as skills.
- key_tasks: at most 5 short phrases in the ad's language.
- job_type: 1-4 Hungarian words, e.g. "rendszergazda", "bérszámfejtő", "ápoló", \
"raktári munkatárs". Hungarian even when the ad is in English.
- weekly_hours: the working hours per week if the ad states them. Daily hours count \
five days ("napi 4 óra" → 20). A range counts its lower end ("heti 20-30 óra" → 20). \
null when the hours are not stated or are flexible ("rugalmas"), and for shift \
patterns without a weekly figure ("12 órás műszak", "4 nap dolgozol, 4 pihensz").
- role_family (only when the schema asks for it): the one family from the "Role \
families" list that fits what the person will do day to day. Judge by the main tasks, \
not by the employer's industry or words like "junior" or "entry level". Use "other" \
when none of the families fits well.
"""

# Added to SYSTEM_PROMPT when the reading also writes the English words (english=True).
# The line on years belongs to it: with the English rule, "2-3 years" was read as 1.
ENGLISH_RULE = """\
- min_years_experience: a range counts its lower end ("2-3 years" → 2, "3-5 év" → 3).
- english: the ad's title and the items you listed in key_tasks, skills_required and \
qualifications_required, in plain English, for a reader who knows no Hungarian. Same \
items, same order, nothing added; an empty list stays empty. Keep the names of tools, \
products, companies and towns; use the usual English job title ("rendszergazda" → \
"System administrator"), without the Hungarian in brackets. null only when the title \
and the ad are already in English.
"""


@dataclass(frozen=True)
class AdInput:
    """What the extractor reads about one ad."""

    title: str
    text: str
    page: tuple[tuple[str, str], ...] = ()  # (label, value): the site's own fields


def user_message(ad: AdInput, families: Sequence[str] = ()) -> str:
    parts = [f"Cím: {ad.title}"]
    if ad.page:
        lines = "\n".join(f"- {label}: {value}" for label, value in ad.page)
        parts.append(f"Page data (the job site's own fields):\n{lines}")
    if families:
        lines = "\n".join(f"- {name}" for name in families)
        parts.append(f"Role families (choose one, or other):\n{lines}")
    parts.append(f"Ad text:\n{ad.text}")
    return "\n\n".join(parts)


def prompt_version_for(families: Sequence[str]) -> str:
    """PROMPT_VERSION plus a short hash of the family list (order-independent).

    Stored with each extraction: editing the list makes every open posting pending
    again, so its role family is read against the new list.
    """
    if not families:
        return PROMPT_VERSION
    text = json.dumps(sorted(families), ensure_ascii=False)
    return f"{PROMPT_VERSION}:{hashlib.sha256(text.encode('utf-8')).hexdigest()[:8]}"


def good_versions(version: str) -> tuple[str, ...]:
    """The versions whose facts count as read for `version`: itself, and the older ones
    in STILL_GOOD read against the same family list."""
    return (
        version,
        *(
            version.replace(PROMPT_VERSION, old, 1)
            for old in STILL_GOOD
            if version.startswith(PROMPT_VERSION)
        ),
    )


@dataclass(frozen=True)
class Usage:
    input_tokens: int  # plain input: not written to or read from the cache
    output_tokens: int
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0

    @classmethod
    def of(cls, usage: Any) -> "Usage":
        """From an API answer's `usage` (the cache fields may be missing or None)."""
        return cls(
            usage.input_tokens,
            usage.output_tokens,
            getattr(usage, "cache_creation_input_tokens", None) or 0,
            getattr(usage, "cache_read_input_tokens", None) or 0,
        )


class ExtractionInvalid(Exception):
    """The model answered, but not with usable facts."""

    def __init__(self, reason: str, usage: Usage) -> None:
        super().__init__(reason)
        self.reason = reason
        self.usage = usage


CREDIT_PHRASE = "credit balance"  # in Anthropic's "credit balance is too low" error
REASON_MESSAGE_CHARS = 200  # how much of Anthropic's error message a reason keeps


class ExtractorUnavailable(Exception):
    """The API could not be used; fatal means no point trying more ads this run.

    credit: Anthropic said the account's credit is used up.
    """

    def __init__(self, reason: str, *, fatal: bool, credit: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.fatal = fatal
        self.credit = credit


def unavailable_from(exc: anthropic.APIStatusError) -> ExtractorUnavailable:
    """An HTTP error from the API, with Anthropic's own message when it sent one.

    A credit error is fatal: every further call this run would fail the same way.
    """
    body = exc.body
    message = ""
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str):
            message = error["message"][:REASON_MESSAGE_CHARS]
    reason = (
        f"HTTP {exc.status_code}: {message}" if message else f"HTTP {exc.status_code}"
    )
    credit = CREDIT_PHRASE in message.casefold()
    return ExtractorUnavailable(reason, fatal=credit, credit=credit)


@contextmanager
def _api_errors() -> Iterator[None]:
    """Turn the SDK's errors into ExtractorUnavailable, fatal when retrying is useless."""
    try:
        yield
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
        raise ExtractorUnavailable(
            f"API key rejected (HTTP {exc.status_code})", fatal=True
        ) from exc
    except anthropic.APIStatusError as exc:
        raise unavailable_from(exc) from exc
    except anthropic.APIError as exc:
        raise ExtractorUnavailable(type(exc).__name__, fatal=False) from exc


class BatchNotStarted(ExtractorUnavailable):
    """A passing API error while creating the batch: nothing was sent or paid for, so
    the ads can be read one at a time instead."""


BATCH_MAX_WAIT = 1800.0  # seconds a run waits for its batch before cancelling it
BATCH_CANCEL_WAIT = 120.0  # seconds to wait for a cancelled batch to end
_CUSTOM_ID = "posting-"

# One batch answer: the facts and their usage, or why the answer was unusable.
type BatchResult = tuple[Facts, Usage] | ExtractionInvalid


def poll_delay(waited: float) -> float:
    """Seconds to sleep before the next status check, given the seconds waited so far.

    Early checks catch the usual quick batch; later ones can be rarer.
    10 s for the first 100 s, then a tenth of the time waited, at most 60 s.
    """
    return min(60.0, max(10.0, waited / 10))


def _ride_out[T](call: Callable[[], T], what: str, batch_id: str) -> T | None:
    """The call's answer; None after a passing API error (logged), which the waiting
    batch survives. A fatal error (key, credit) still ends the wait."""
    try:
        with _api_errors():
            return call()
    except ExtractorUnavailable as exc:
        if exc.fatal:
            raise
        log.warning("batch %s: %s failed (%s), waiting on", batch_id, what, exc.reason)
        return None


def _posting_id(custom_id: str) -> int | None:
    """posting-12 -> 12; None for an id this code did not send."""
    number = custom_id.removeprefix(_CUSTOM_ID)
    return int(number) if number != custom_id and number.isdigit() else None


class FactExtractor(Protocol):
    model: str
    prompt_version: str

    def extract(self, ad: AdInput) -> tuple[Facts, Usage]: ...


@runtime_checkable
class BatchExtractor(FactExtractor, Protocol):
    """An extractor that can also read many ads in one Message Batch."""

    def extract_batch(
        self,
        ads: Mapping[int, AdInput],
        *,
        clock: Callable[[], float] = ...,
        sleep: Callable[[float], None] = ...,
        delay: Callable[[float], float] | None = ...,
    ) -> dict[int, BatchResult]: ...


class ClaudeExtractor:
    def __init__(
        self,
        client: anthropic.Anthropic,
        *,
        model: str = EXTRACT_MODEL,
        families: Sequence[str] = (),
        english: bool = True,
    ) -> None:
        """english=False: the English words are not asked (no tokens spent on them);
        translate.py adds them. The facts are the same, so is the prompt version."""
        self._client = client
        self.model = model
        self.families = tuple(families)
        self.prompt_version = prompt_version_for(self.families)
        self._schema: dict[str, Any] = facts_schema(self.families, english=english)
        self._system = SYSTEM_PROMPT + (ENGLISH_RULE if english else "")

    def params(self, ad: AdInput) -> dict[str, Any]:
        """The Messages API request for one ad: sent live, or as one batch request."""
        return {
            "model": self.model,
            "max_tokens": 4096,
            # The same for every ad: cached. 1 h, since a batch's requests run in any
            # order over up to an hour; the ad (in messages) comes after the mark.
            "system": [
                {
                    "type": "text",
                    "text": self._system,
                    "cache_control": {"type": "ephemeral", "ttl": "1h"},
                }
            ],
            # Haiku 5.5 rejects temperature and disabled thinking; low effort keeps it cheap.
            "output_config": {
                "effort": "low",
                "format": {"type": "json_schema", "schema": self._schema},
            },
            "messages": [{"role": "user", "content": user_message(ad, self.families)}],
        }

    def extract(self, ad: AdInput) -> tuple[Facts, Usage]:
        with _api_errors():
            response = self._client.messages.create(**self.params(ad))
        return self.answer(response)

    def extract_batch(
        self,
        ads: Mapping[int, AdInput],
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        delay: Callable[[float], float] | None = None,
    ) -> dict[int, BatchResult]:
        """Read the ads (posting id -> ad) in one Message Batch, at half price.

        Waits until the batch ends, at most BATCH_MAX_WAIT seconds; then cancels it and
        keeps what finished. A posting missing from the result was not read (an error,
        an expiry, the timeout): it stays pending for the next run.
        """
        if not ads:
            return {}
        delay = delay or poll_delay
        batches = self._client.messages.batches
        try:
            with _api_errors():
                batch = batches.create(
                    requests=[
                        Request(
                            custom_id=f"{_CUSTOM_ID}{pid}",
                            params=cast(
                                MessageCreateParamsNonStreaming, self.params(ad)
                            ),
                        )
                        for pid, ad in ads.items()
                    ]
                )
        except ExtractorUnavailable as exc:
            if exc.fatal:
                raise
            raise BatchNotStarted(exc.reason, fatal=False) from exc
        with _api_errors():
            batch_id = batch.id
            start = clock()
            deadline = start + BATCH_MAX_WAIT
            cancelled = False
            while batch.processing_status != "ended":
                if clock() >= deadline:
                    if cancelled:
                        log.warning("batch %s did not end after cancel", batch.id)
                        return {}
                    log.warning("batch %s still running: cancelled", batch.id)
                    # Refused when the batch has just ended: its answers still count.
                    _ride_out(lambda: batches.cancel(batch_id), "cancel", batch_id)
                    cancelled = True
                    deadline = clock() + BATCH_CANCEL_WAIT
                sleep(delay(clock() - start))
                # A failed check is not the batch failing: it runs on, already paid for.
                batch = (
                    _ride_out(lambda: batches.retrieve(batch_id), "check", batch_id)
                    or batch
                )
            results: dict[int, BatchResult] = {}
            unanswered: Counter[str] = Counter()
            for item in batches.results(batch.id):
                pid = _posting_id(item.custom_id)
                if pid is None or pid not in ads:
                    continue
                if item.result.type != "succeeded":
                    unanswered[item.result.type] += 1
                    continue
                try:
                    results[pid] = self.answer(item.result.message)
                except ExtractionInvalid as exc:
                    results[pid] = exc
        if unanswered:
            log.warning(
                "batch %s: %s",
                batch_id,
                ", ".join(f"{n} {kind}" for kind, n in sorted(unanswered.items())),
            )
        return results

    def answer(self, response: anthropic.types.Message) -> tuple[Facts, Usage]:
        """The facts in one answer, live or from a batch; ExtractionInvalid if unusable."""
        usage = Usage.of(response.usage)
        if response.stop_reason in ("refusal", "max_tokens"):
            raise ExtractionInvalid(f"stop_reason {response.stop_reason}", usage)
        text = next((b.text for b in response.content if b.type == "text"), "")
        if not text:
            raise ExtractionInvalid("no text in the answer", usage)
        try:
            return Facts.model_validate_json(text), usage
        except pydantic.ValidationError as exc:
            raise ExtractionInvalid(
                f"schema mismatch ({exc.error_count()} errors)", usage
            ) from exc
