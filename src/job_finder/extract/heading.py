"""The title and company of a hand-added job, read from the pasted ad (docs/plan-add-job.md).

Collector ads get these from the site's card; a pasted ad has only its text. A small
call of its own, so the extraction prompt (and its PROMPT_VERSION) stays untouched.
"""

from typing import Any, Protocol

import anthropic
import pydantic

from job_finder.config import EXTRACT_MODEL
from job_finder.extract.ai import ExtractionInvalid, ExtractorUnavailable, Usage

HEADING_VERSION = "heading-1"

HEADING_PROMPT = """\
You read one job ad that a person copied from a web page and pasted, and record two \
things about it in the given JSON schema.

- title: the job's own title as the ad names it, in the ad's language and wording \
("Rendszergazda", "Junior Python Developer"). Not a slogan, a greeting or a section \
heading ("Join our team!", "Rólunk", "Responsibilities"). When the ad names no title, \
the shortest phrase it uses for the job.
- company: the employer that hires, as the ad names it ("Példa Kft."), or null. A \
recruiting agency's name only when the ad names no employer. Never a job site's name.

Copy names as written; don't translate or shorten them.\
"""


class Heading(pydantic.BaseModel):
    title: str = pydantic.Field(min_length=1, max_length=200)
    company: str | None = pydantic.Field(max_length=200)

    @pydantic.field_validator("title", "company")
    @classmethod
    def _trimmed(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("blank")
        return value


_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "company": {"type": ["string", "null"]},
    },
    "required": ["title", "company"],
    "additionalProperties": False,
}


class HeadingReader(Protocol):
    model: str

    def read_heading(self, text: str) -> tuple[Heading, Usage]: ...


class ClaudeHeadingReader:
    def __init__(
        self, client: anthropic.Anthropic, *, model: str = EXTRACT_MODEL
    ) -> None:
        self._client = client
        self.model = model

    def read_heading(self, text: str) -> tuple[Heading, Usage]:
        try:
            response = self._client.messages.create(
                model=self.model,
                max_tokens=512,
                system=HEADING_PROMPT,
                # As the extractor: Haiku takes no temperature; low effort keeps it cheap.
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": _SCHEMA},
                },
                messages=[{"role": "user", "content": f"Job ad:\n{text}"}],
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
        text_out = next((b.text for b in response.content if b.type == "text"), "")
        try:
            return Heading.model_validate_json(text_out), usage
        except pydantic.ValidationError as exc:
            raise ExtractionInvalid(
                f"schema mismatch ({exc.error_count()} errors)", usage
            ) from exc
