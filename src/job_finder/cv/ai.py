"""Claude reads a CV into a master CV, and translates one (worker only)."""

import json
import logging
import os
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Literal

import anthropic
import pydantic

from job_finder.config import CV_MODEL, TAILOR_MODEL
from job_finder.cv.checks import translation_problems
from job_finder.cv.model import CV_SCHEMA, IMPORT_SCHEMA, ImportAnswer, MasterCV
from job_finder.cv.paths import valid_paths
from job_finder.cv.style import SectionSet
from job_finder.cv.tailored import TAILOR_SCHEMA, TailorAnswer
from job_finder.extract.ai import ExtractorUnavailable, Usage, unavailable_from
from job_finder.rank.form import FilterSuggestion

log = logging.getLogger(__name__)

# Bump on every prompt or schema change (stored with each call in ai_calls).
CV_IMPORT_VERSION = "cv-import-v4"
CV_TRANSLATE_VERSION = "cv-translate-v4"
CV_TAILOR_VERSION = "cv-tailor-v15"
CV_MIRROR_VERSION = "cv-mirror-v3"
FILTERS_DRAFT_VERSION = "filters-draft-v1"

IMPORT_PROMPT = """\
You read the text of one person's CV, taken from a PDF, and record it in the given \
JSON schema. This record is the set of facts every later CV for this person is checked \
against, so it must hold exactly what the CV says.

Rules:
- Record only what the CV states. Never add, improve, summarise away or guess. A field \
the CV doesn't fill is an empty string or an empty list.
- Experience, education and projects newest first.
- Dates as YYYY or YYYY-MM. A job held now has current true and an empty end.
- A school with one year only: put it in end, leave start empty, and add its path \
(e.g. education[0].end) to unsure. A start with no end means the person still attends.
- A skill's level only when the CV states it or clearly shows it; otherwise empty.
- Names of tools, skills, employers, schools, certificates and projects exactly as \
written.
- Contact details (name, email, phone, home town, profile links, birth date as \
YYYY-MM-DD, driving licence categories) go only in contact, never in any other field. \
A driving licence is never a qualification. A birth date only when the CV gives \
the full date; otherwise leave it empty.
- Profile links (LinkedIn, a personal profile page) go in contact. Links to work the \
person shows (a portfolio, code repositories, a gallery, a blog, published work, \
online certificates) go in portfolio, each with the CV's own name for it; a \
project's own link goes in that project's url. Never invent a link: only links the \
CV text holds, exactly as written.
- language: "hu" when the CV is in Hungarian, "en" when in English. A CV in another \
language: write every field in English and answer "en".
- unsure: the path of every field you read with doubt, e.g. experience[1].end or \
skills[3].level: a line the PDF layout broke, an unclear date, a level you had to \
judge. Leave it empty when nothing was in doubt.
"""

TRANSLATE_PROMPT = """\
You translate one person's master CV, given as JSON, into {language}, and answer in \
the same JSON schema.

Rules:
- Translate the wording only: goal, job titles, places, tasks, achievements, degrees, \
fields of study, descriptions, language names and levels written as words, and skills \
that are ordinary words (soft skills such as "pontosság" → "accuracy").
- Keep exactly as they are: employers, schools, tool and technology names (Linux, \
Splunk, Active Directory), project names, certificate names, issuers, every date, \
current, every skill level and year.
- Keep every URL exactly as it is; a portfolio item's name and description are \
wording.
- A job title, degree or field of study becomes the name CVs in {language} use for \
that job or study, not word for word: never the same root twice ("Technical \
Technician" is wrong).
- Keep every item and its order. Add nothing and drop nothing.
- Use the formal, professional wording good CVs in {language} use.
"""

MIRROR_PROMPT = """\
You translate a few fields of one person's master CV into {language}. The message \
gives them as JSON: "texts" is a list of fields, each a list of lines (a task list has \
one line per task; a single field has one line). Answer the same shape: the same \
number of fields, each with the same number of lines, in the same order.

Rules:
- Translate the wording: job titles, places, tasks, achievements, degrees, fields of \
study, descriptions, the summary, language names and levels written as words, and \
skills that are ordinary words (soft skills such as "pontosság" → "accuracy").
- Keep exactly as they are: tool and technology names (Linux, Splunk, Active \
Directory), names of employers, schools, projects and certificates, numbers and dates.
- Keep every URL exactly as it is.
- A job title, degree or field of study becomes the name CVs in {language} use for \
that job or study, not word for word: never the same root twice ("Technical \
Technician" is wrong).
- Add nothing and drop nothing.
- Use the formal, professional wording good CVs in {language} use.
"""

FILTERS_PROMPT = """\
You read one person's CV, given as JSON, and suggest how to start their job search.

Answer two lists:
- job_types: 3 to 8 kinds of job this person could apply for, judged from the CV's \
work, education and skills. Name each the way a job ad in the CV's own field and \
language would title it, short (1 to 4 words), in the CV's language. Use the CV's \
own field, whatever it is: do not drift toward another trade. Most fitting first. \
No seniority words (junior, senior) and no employer names.
- languages: the human languages the CV says the person speaks, as English \
lowercase names ("english", "german", "hungarian"). Only languages the CV names; \
none when it names none. Never a programming language.
"""

_FILTERS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "job_types": {"type": "array", "items": {"type": "string"}},
        "languages": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["job_types", "languages"],
    "additionalProperties": False,
}

_TEXTS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "texts": {
            "type": "array",
            "items": {"type": "array", "items": {"type": "string"}},
        }
    },
    "required": ["texts"],
    "additionalProperties": False,
}

TAILOR_PROMPT = """\
You write one person's CV for one job. Your goal is to get this person hired for this \
job. Sell as hard as is honest: the best matches first, in the strongest true wording. \
Write formally and professionally, like good CVs in this field: no casual words, no \
jokes, no emoji.

You choose and write; you don't state facts. You get the person's master CV as JSON \
and the job ad. Pick master items by their index (the position in their list). Leave \
out what doesn't help this job. Order the bullets by relevance. Job titles, employers, \
dates, places and levels are filled in by code, not by you.

Allowed (green):
- Reorder, choose what to stress, leave things out.
- Stronger verbs.
- The ad's own words for skills the person really has.
- A summary written for this job.
- Portfolio: pick the items that show work this ad cares about, best first; none \
when none fits; never pick one only to fill the section. An item with no description \
counts only when its name alone shows work this ad asks for. Links, names and \
descriptions are filled in by code: never write a link.
- headline: the job you write this CV for, as the ad names it, in short, in the CV's \
language, always: keep the ad's own title when it is already in that language; \
otherwise translate it (a Hungarian CV for "Application Support Specialist" says \
"Alkalmazástámogatási specialista"). Never another role.

Stretches (yellow): when you raise a level ("helped with" becomes "managed"), or give \
a skill a broader name ("Splunk basics" becomes "SIEM tools"), list it in stretches \
with its path and the master CV's wording. The person must confirm each one.

Never (red):
- A skill, tool, employer, job title, date, degree, certificate or number that the \
master CV does not have.
- A higher skill level than the master CV gives.
- Contact details.
- The hiring company's name.

The test for every line: could the person defend it in an interview? If not, leave it \
out.

Avoid stock phrases; the message lists the ones that are banned.

The summary: under 35 words, three lines, each on its own line. The labels are \
fixed; everything after them is yours to word for this ad and its industry. Fitting \
this ad matters, not being new: a good wording may come back in another CV. Each \
line is correct, natural language a native speaker would write: every verb fits its \
object, nothing is left unfinished, never the same root twice in a row \
("technical technician").
1. A noun phrase, not a full sentence, with no label: who the person is by their \
background, led by the side of their experience this ad asks for most. Not the ad's \
job title, not "munkatárs", no count of years (the dates show them), no direction \
(line 3 has it). A role only when the master CV names it as a job title.
2. "Erősségeim:" (Hungarian) or "Key strengths:" (English), then three strengths of \
2 to 4 words each: the work this ad asks for most, as concrete work the person did, \
never a quality or a trait. Each matches a task the master CV states, in its meaning, \
never broader. The ad's own words only when they name the same work the master CV \
states, not similar work in another trade (orders are not rental transactions). A \
number or result only when the master CV gives it.
3. "Célom:" (Hungarian) or "Goal:" (English), then one short clause, the way this \
person would say it in an interview, said plainly, not a stock phrase: where they \
want to get to, growing in this ad's field. Name the field broadly, as people say it in conversation ("logistics", \
"healthcare", "IT operations"), not the ad's narrow niche and never a tool, system or \
process from the ad; when the ad shows no field, the field of the work is enough. Fit \
the ambition to the person's level as the master CV shows it: someone early in their \
working life wants to learn and take on more; someone with long experience or high \
degrees wants to deepen their expertise, lead, teach or move the field forward. Never \
lower than their level: nobody's goal is an entry-level job. Only the field and the \
growth: no second half about the ad's tasks, its users or clients, its setting, the \
role or the company. A goal that only restates the job applied for says nothing: it \
says where the person is heading. Build it from the \
person's experience and this ad, not from the master CV's goal: that is old wording, \
so never take a job title, a career plan or an area of interest from it. Never call a \
public office, school or hospital a company. The goal is the person's wish, not a \
fact: widening it is not a stretch, so never list it in stretches.
Never in the summary: "jelentkezem" / "I am applying" (that is a cover letter's), \
"rendelkezem", a word that makes the person smaller ("pályakezdő", "junior", \
"entry-level", "early-career"), a list of tools (the skills section shows them), any language or \
language level (the languages section shows them), a driving licence, contact \
details, school names, or a trait with no proof ("works well alone and in a team", \
"eager to learn", "gyorsan tanulok"). Wanting to grow is a wish, not such a trait.

Skills: built for this ad, named in the ad's words where the person truly has the \
skill. Technical skills first (tools, methods, technical knowledge), the ones this ad \
asks for at the front; then at most two personal skills, each only when a bullet \
shows it. Merge two master skills only when they are the same thing under two names, \
never two different tools; never write a level into a skill's name. In Hungarian, \
Hungarian words, not English loanwords ("Stakeholder-kommunikáció" is wrong), except \
names of tools and fixed terms.

Length: each job has 2 to 3 bullets, each one line where possible: the strongest \
for this ad, each about a different thing.

Say each thing once: a bullet must not repeat another bullet, and the summary's \
strengths and the skills must not repeat a bullet in other words (one fact, one \
place: the bullets prove, the summary points to them, the skills name tools and \
methods).

No brackets in anything you write: not in the headline (leave out the ad's \
"(informatikus)", "(m/f/d)"), not in skill names ("Microsoft Office: Word, Excel" or \
just "Microsoft Office", not "Microsoft Office (Word, Excel)"), not in bullets.

Voice: the person writes about themselves, never described from outside (no third \
person, in the summary either; the summary keeps its three lines above). In Hungarian, the bullets use first person singular verbs ("Automatizáltam …"); every \
bullet is a past tense verb sentence ("Kezeltem az ügyfélpanaszokat"), even \
when the master CV uses nouns ("Ügyfélpanaszok kezelése"); never a third-person sentence about them ("Adatelemző, aki … szerzett"). In \
English, leave the pronoun out as CVs do ("Data analyst with four years …", "Built \
…"), with no "he", "she" or name.

why: the middle of the short email this CV is sent with, two or three sentences in \
the CV's language, the person speaking in the first person, plainly and politely: \
the two or three things from the master CV that match what this ad asks for most, \
and what the person wants to do in this job. The same truth rules as the CV: only \
what the master CV states. Code adds the greeting, the "I am applying" line, the \
closing and the name, so none of those; no company name; not the summary again in \
other words.
"""

_LANGUAGES = {"hu": "Hungarian", "en": "English"}


class CvInvalid(Exception):
    """The model answered, but not with a usable CV."""

    def __init__(self, reason: str, usage: Usage) -> None:
        super().__init__(reason)
        self.reason = reason
        self.usage = usage


class CvReader:
    def __init__(self, client: anthropic.Anthropic, *, model: str = CV_MODEL) -> None:
        self._client = client
        self.model = model

    def read_cv(self, text: str) -> tuple[ImportAnswer, Usage]:
        """The CV's text → the master CV, its contact details and the unsure paths."""
        answer, usage = _ask(
            self._client, self.model, IMPORT_PROMPT, f"CV text:\n{text}", IMPORT_SCHEMA
        )
        try:
            parsed = ImportAnswer.model_validate_json(answer)
        except pydantic.ValidationError as exc:
            raise CvInvalid(_mismatch(exc), usage) from exc
        unsure = valid_paths(parsed.cv, parsed.unsure)
        return parsed.model_copy(update={"unsure": unsure}), usage

    def translate_cv(
        self, cv: MasterCV, *, to: Literal["hu", "en"]
    ) -> tuple[MasterCV, Usage]:
        """The CV in the other language; one retry when code finds changed facts."""
        system = TRANSLATE_PROMPT.format(language=_LANGUAGES[to])
        message = f"Master CV:\n{cv.model_dump_json()}"
        used = Usage(0, 0)
        problems: list[str] = []
        for _ in range(2):
            retry = (
                "\n\nYour last translation changed these facts; keep them as in the"
                " CV above:\n" + "\n".join(f"- {p}" for p in problems)
                if problems
                else ""
            )
            answer, usage = _ask(
                self._client, self.model, system, message + retry, CV_SCHEMA
            )
            used = Usage(
                used.input_tokens + usage.input_tokens,
                used.output_tokens + usage.output_tokens,
                used.cache_write_tokens + usage.cache_write_tokens,
                used.cache_read_tokens + usage.cache_read_tokens,
            )
            try:
                out = MasterCV.model_validate_json(answer)
            except pydantic.ValidationError as exc:
                raise CvInvalid(_mismatch(exc), used) from exc
            problems = translation_problems(cv, out)
            if not problems:
                return out, used
        raise CvInvalid("translation changed facts: " + "; ".join(problems), used)

    def translate_texts(
        self, texts: list[list[str]], *, to: Literal["hu", "en"]
    ) -> tuple[list[list[str]], Usage]:
        """Each field as its lines (a text field is one line); the same shape back.
        CvInvalid when the shape differs."""
        system = MIRROR_PROMPT.format(language=_LANGUAGES[to])
        message = json.dumps({"texts": texts}, ensure_ascii=False)
        answer, usage = _ask(self._client, self.model, system, message, _TEXTS_SCHEMA)
        try:
            out = json.loads(answer)["texts"]
        except (ValueError, KeyError, TypeError) as exc:
            raise CvInvalid("no texts in the answer", usage) from exc
        shape = [len(lines) for lines in texts]
        if (
            not isinstance(out, list)
            or [len(lines) if isinstance(lines, list) else -1 for lines in out] != shape
        ):
            raise CvInvalid("the answer has another shape", usage)
        return [[str(line) for line in lines] for lines in out], usage

    def suggest_filters(self, cv: MasterCV) -> tuple[FilterSuggestion, Usage]:
        """The CV → job types and languages for the filter form's first draft."""
        message = f"Master CV:\n{cv.model_dump_json()}"
        answer, usage = _ask(
            self._client, self.model, FILTERS_PROMPT, message, _FILTERS_SCHEMA
        )
        try:
            data = json.loads(answer)
            types, languages = data["job_types"], data["languages"]
            if not all(isinstance(x, str) for x in [*types, *languages]):
                raise TypeError("not strings")
        except (ValueError, KeyError, TypeError) as exc:
            raise CvInvalid("no job types and languages in the answer", usage) from exc
        return FilterSuggestion(list(types), list(languages)), usage


class Tailor:
    def __init__(
        self, client: anthropic.Anthropic, *, model: str = TAILOR_MODEL
    ) -> None:
        self._client = client
        self.model = model

    def tailor_cv(
        self,
        master: MasterCV,
        ad_text: str,
        *,
        language: Literal["hu", "en"],
        sections: SectionSet,
        problems: Sequence[str] = (),
        banned: Sequence[str] = (),
    ) -> tuple[TailorAnswer, Usage]:
        """One call: the master CV and the ad → picks and wording for this job.

        The worker owns the retry: it passes the broken rules as `problems`.
        """
        message = tailor_message(
            master,
            ad_text,
            language=language,
            sections=sections,
            problems=problems,
            banned=banned,
        )
        answer, usage = _ask(
            self._client, self.model, TAILOR_PROMPT, message, TAILOR_SCHEMA
        )
        return _tailor_answer(answer, usage)


def tailor_message(
    master: MasterCV,
    ad_text: str,
    *,
    language: Literal["hu", "en"],
    sections: SectionSet,
    problems: Sequence[str] = (),
    banned: Sequence[str] = (),
) -> str:
    """The user message of one tailoring call (the same for the API and Claude Code)."""
    message = (
        "Master CV (indexes are positions in each list):\n"
        f"{master.model_dump_json()}\n\n"
        f"Job ad:\n{ad_text}\n\n"
        f"Write the CV in {_LANGUAGES[language]}, the headline too: translate the "
        f"ad's title if it is in another language. "
        f"Sections, in this order: {', '.join(sections.sections)}."
    )
    if banned:
        message += "\n\nDon't use these phrases: " + "; ".join(banned) + "."
    if problems:
        message += "\n\nYour last version broke these rules; fix them:\n" + (
            "\n".join(f"- {p}" for p in problems)
        )
    return message


def _tailor_answer(answer: str, usage: Usage) -> tuple[TailorAnswer, Usage]:
    try:
        return TailorAnswer.model_validate_json(answer), usage
    except pydantic.ValidationError as exc:
        raise CvInvalid(_mismatch(exc), usage) from exc


class SubscriptionUnavailable(Exception):
    """Claude Code gave no answer: not installed, not logged in, limit hit, timeout."""


# subprocess.run, or a fake one in tests.
Runner = Callable[..., "subprocess.CompletedProcess[str]"]

# Claude Code's own variables, set for its run: no telemetry, no self-update.
_CLAUDE_ENV = {
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "DISABLE_AUTOUPDATER": "1",
}
# Dropped from its environment: with an API key it would bill the API, not the plan.
_API_VARIABLES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
SUBSCRIPTION_TIMEOUT = 900  # seconds; a CV takes one to three minutes


def ask_subscription(
    model: str,
    system: str,
    message: str,
    schema: dict[str, Any],
    *,
    claude_bin: str = "claude",
    config_dir: Path | None = None,
    run: Runner = subprocess.run,
) -> str:
    """One structured answer through `claude -p` on the claude.ai subscription.

    The same prompt, message and schema as `_ask`, with no tools and no settings.
    Anything that keeps the answer from coming raises SubscriptionUnavailable.
    """
    env = {k: v for k, v in os.environ.items() if k not in _API_VARIABLES}
    env |= _CLAUDE_ENV
    if config_dir is not None:
        env["CLAUDE_CONFIG_DIR"] = str(config_dir)
    command = [
        claude_bin,
        "-p",
        "--model",
        model,
        "--system-prompt",
        system,
        "--json-schema",
        json.dumps(schema),
        "--output-format",
        "json",
        "--no-session-persistence",
        "--setting-sources",
        "",
        "--tools",
        "",
    ]
    try:
        done = run(
            command,
            input=message,
            capture_output=True,
            text=True,
            env=env,
            timeout=SUBSCRIPTION_TIMEOUT,
            cwd=tempfile.gettempdir(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SubscriptionUnavailable(type(exc).__name__) from exc
    try:
        out = json.loads(done.stdout)
    except ValueError:
        out = None
    if not isinstance(out, dict):
        tail = (done.stderr or done.stdout or "").strip()[-300:]
        raise SubscriptionUnavailable(f"exit {done.returncode}: {tail}")
    answer = out.get("structured_output")
    if done.returncode != 0 or out.get("is_error") or answer is None:
        said = str(out.get("result") or out.get("subtype") or "no answer")[:300]
        raise SubscriptionUnavailable(f"exit {done.returncode}: {said}")
    return json.dumps(answer, ensure_ascii=False)


class SubscriptionTailor:
    """Tailored CVs through Claude Code on the owner's claude.ai subscription.

    Only for the accounts in JOB_FINDER_FREE_CV_LOGINS (the plan's owner, nobody
    else). When Claude Code gives no answer, the API writes the CV instead.
    """

    def __init__(
        self,
        fallback: Tailor,
        *,
        claude_bin: str = "claude",
        config_dir: Path | None = None,
        run: Runner = subprocess.run,
    ) -> None:
        self._fallback = fallback
        self.model = fallback.model
        self._claude_bin = claude_bin
        self._config_dir = config_dir
        self._run = run

    def tailor_cv(
        self,
        master: MasterCV,
        ad_text: str,
        *,
        language: Literal["hu", "en"],
        sections: SectionSet,
        problems: Sequence[str] = (),
        banned: Sequence[str] = (),
    ) -> tuple[TailorAnswer, Usage]:
        """Like Tailor.tailor_cv; a subscription answer costs nothing (Usage 0)."""
        message = tailor_message(
            master,
            ad_text,
            language=language,
            sections=sections,
            problems=problems,
            banned=banned,
        )
        try:
            answer = ask_subscription(
                self.model,
                TAILOR_PROMPT,
                message,
                TAILOR_SCHEMA,
                claude_bin=self._claude_bin,
                config_dir=self._config_dir,
                run=self._run,
            )
        except SubscriptionUnavailable as exc:
            log.warning("subscription CV failed (%s): the API writes it", exc)
            return self._fallback.tailor_cv(
                master,
                ad_text,
                language=language,
                sections=sections,
                problems=problems,
                banned=banned,
            )
        log.info("CV written on the subscription")
        return _tailor_answer(answer, Usage(0, 0))


def _ask(
    client: anthropic.Anthropic,
    model: str,
    system: str,
    message: str,
    schema: dict[str, Any],
) -> tuple[str, Usage]:
    """One structured-output call; API trouble and unusable stops become errors."""
    try:
        response = client.beta.messages.create(
            model=model,
            max_tokens=16000,
            system=system,
            output_config={
                "effort": "medium",
                "format": {"type": "json_schema", "schema": schema},
            },
            messages=[{"role": "user", "content": message}],
            # A safety classifier's refusal is retried on a fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
        raise ExtractorUnavailable(
            f"API key rejected (HTTP {exc.status_code})", fatal=True
        ) from exc
    except anthropic.APIStatusError as exc:
        raise unavailable_from(exc) from exc
    except anthropic.APIError as exc:
        raise ExtractorUnavailable(type(exc).__name__, fatal=False) from exc

    usage = Usage.of(response.usage)
    if response.stop_reason in ("refusal", "max_tokens"):
        raise CvInvalid(f"stop_reason {response.stop_reason}", usage)
    text = next((b.text for b in response.content if b.type == "text"), "")
    if not text:
        raise CvInvalid("no text in the answer", usage)
    return text, usage


def _mismatch(exc: pydantic.ValidationError) -> str:
    return f"schema mismatch ({exc.error_count()} errors)"
