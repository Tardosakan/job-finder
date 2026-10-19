"""Claude reads one ad and answers with Facts (structured output)."""

from dataclasses import dataclass
from typing import Protocol

import anthropic
import pydantic

from job_finder.config import EXTRACT_MODEL
from job_finder.extract.facts import FACTS_SCHEMA, Facts

# Bump on every prompt or schema change: postings are then extracted again.
PROMPT_VERSION = "extract-v4"  # v2 page fields, v3 text beyond card, v4 either/or

SYSTEM_PROMPT = """\
You read one job ad from a Hungarian job site and record facts about it in the given \
JSON schema. Ads are usually in Hungarian, sometimes in English.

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
- Skills are short tool, technology or skill names as written in the ad \
(e.g. "Linux", "Active Directory", "ITIL").
- key_tasks: at most 5 short phrases in the ad's language.
- job_type: 1-4 Hungarian words, e.g. "rendszergazda", "helpdesk munkatárs".
"""


@dataclass(frozen=True)
class AdInput:
    """What the extractor reads about one ad."""

    title: str
    text: str
    page: tuple[tuple[str, str], ...] = ()  # (label, value): the site's own fields


def user_message(ad: AdInput) -> str:
    parts = [f"Cím: {ad.title}"]
    if ad.page:
        lines = "\n".join(f"- {label}: {value}" for label, value in ad.page)
        parts.append(f"Page data (the job site's own fields):\n{lines}")
    parts.append(f"Ad text:\n{ad.text}")
    return "\n\n".join(parts)


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int


class ExtractionInvalid(Exception):
    """The model answered, but not with usable facts."""

    def __init__(self, reason: str, usage: Usage) -> None:
        super().__init__(reason)
        self.reason = reason
        self.usage = usage


class ExtractorUnavailable(Exception):
    """The API could not be used; fatal means no point trying more ads this run."""

    def __init__(self, reason: str, *, fatal: bool) -> None:
        super().__init__(reason)
        self.reason = reason
        self.fatal = fatal


class FactExtractor(Protocol):
    model: str
    prompt_version: str

    def extract(self, ad: AdInput) -> tuple[Facts, Usage]: ...


class ClaudeExtractor:
    prompt_version = PROMPT_VERSION

    def __init__(
        self, client: anthropic.Anthropic, *, model: str = EXTRACT_MODEL
    ) -> None:
        self._client = client
        self.model = model

    def extract(self, ad: AdInput) -> tuple[Facts, Usage]:
        try:
            response = self._client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                # Haiku 5.5 rejects temperature and disabled thinking; low effort keeps it cheap.
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": FACTS_SCHEMA},
                },
                messages=[{"role": "user", "content": user_message(ad)}],
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise ExtractorUnavailable(
                f"API key rejected (HTTP {exc.status_code})", fatal=True
            ) from exc
        except anthropic.APIStatusError as exc:
            raise ExtractorUnavailable(f"HTTP {exc.status_code}", fatal=False) from exc
        except anthropic.APIError as exc:
            raise ExtractorUnavailable(type(exc).__name__, fatal=False) from exc

        usage = Usage(response.usage.input_tokens, response.usage.output_tokens)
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
