"""Test data builders shared by several test files."""

import struct
import zlib
from collections.abc import Sequence
from datetime import date
from typing import TYPE_CHECKING, Any, Literal

import httpx

from job_finder.extract.facts import Facts
from job_finder.sources.base import JobCard

if TYPE_CHECKING:
    from job_finder.cv.model import Contact, MasterCV
    from job_finder.cv.tailored import TailorAnswer, TailoredCV


def card(n: int) -> JobCard:
    return JobCard(
        source="profession",
        source_id=str(n),
        url=f"https://www.profession.hu/allas/x-{n}",
        title=f"Job {n}",
        company=None,
        location=None,
        categories=(),
        requirements=(),
        experience=None,
        salary=None,
        employment=(),
        tags=(),
        posted_text=None,
        posted_on=date(2026, 10, 17),
    )


def ai_facts(**overrides: Any) -> Facts:
    """Neutral AI facts (nothing known) with overrides."""
    base = {
        "work_mode": "unknown",
        "places": [],
        "min_years_experience": None,
        "entry_level_ok": False,
        "student_job": False,
        "education_required": "unknown",
        "education_preferred": "unknown",
        "languages": [],
        "skills_required": [],
        "skills_preferred": [],
        "key_tasks": [],
        "job_type": "",
        "salary_min_huf": None,
        "salary_max_huf": None,
        "salary_period": "unknown",
    }
    return Facts.model_validate({**base, **overrides})


class FakeFetcher:
    """PoliteFetcher stand-in: URL -> (status, body); anything else answers 404."""

    def __init__(self, routes: dict[str, tuple[int, str]]) -> None:
        self.routes = routes
        self.requested: list[str] = []

    def get(self, url: str) -> httpx.Response:
        self.requested.append(url)
        status, body = self.routes.get(url, (404, ""))
        return httpx.Response(status, text=body, request=httpx.Request("GET", url))


def sample_cv() -> "MasterCV":
    """A made-up person's master CV (never a real one)."""
    from job_finder.cv.model import (
        Job,
        Language,
        MasterCV,
        PortfolioItem,
        Project,
        School,
        Skill,
    )

    return MasterCV(
        goal="Rendszergazda szeretnék lenni.",
        experience=[
            Job(
                title="Helpdesk munkatárs",
                employer="Példa Kft.",
                place="Budapest",
                start="2023-03",
                end=None,
                current=True,
                tasks=["Felhasználókat támogattam", "Gépeket telepítettem"],
                achievements=[],
            ),
            Job(
                title="Gyakornok",
                employer="Minta Zrt.",
                place=None,
                start="2022",
                end="2023-02",
                current=False,
                tasks=["Hálózati hibákat kerestem"],
                achievements=["Leltárt rendeztem"],
            ),
        ],
        education=[
            School(
                school="Teszt Egyetem",
                degree="BSc",
                field="Mérnökinformatikus",
                start="2018",
                end="2022",
            )
        ],
        skills=[
            Skill(name="Linux", level="intermediate"),
            Skill(name="Splunk", level=None),
        ],
        languages=[Language(language="angol", level="B2")],
        projects=[
            Project(
                name="Honeypot",
                description=None,
                tools=["Docker"],
                start="2024",
                end=None,
                url="example.org/minta/honeypot",
            )
        ],
        qualifications=[],
        portfolio=[
            PortfolioItem(
                name="Saját weboldal",
                url="https://www.example.hu/minta/",
                description="Leírások az otthoni laborról",
            )
        ],
    )


def sample_master_for_tailoring() -> "MasterCV":
    """sample_cv() with what the tailoring tests need: a "20 servers" achievement
    worded "helped with the migration", and a third skill "Splunk basics" (basic)."""
    from job_finder.cv.model import Skill

    cv = sample_cv()
    first = cv.experience[0].model_copy(
        update={"achievements": ["Helped with the migration of 20 servers"]}
    )
    return cv.model_copy(
        update={
            "experience": [first, *cv.experience[1:]],
            "skills": [*cv.skills, Skill(name="Splunk basics", level="basic")],
        }
    )


def sample_tailor_answer() -> "TailorAnswer":
    """A clean tailoring answer over sample_cv()'s indexes: no new claims, the jobs
    in the wrong order (code sorts them)."""
    from job_finder.cv.tailored import JobPick, ProjectPick, SkillPick, TailorAnswer

    return TailorAnswer(
        headline="",
        summary="Helpdesk munkatárs, aki rendszergazdai szerepre készül.",
        experience=[
            JobPick(
                source=1, bullets=["Hálózati hibákat kerestem", "Leltárt rendeztem"]
            ),
            JobPick(
                source=0, bullets=["Felhasználókat támogattam", "Gépeket telepítettem"]
            ),
        ],
        projects=[
            ProjectPick(
                source=0, description="Csapdaszerver a támadások megfigyelésére."
            )
        ],
        skills=[
            SkillPick(name="Linux", sources=[0]),
            SkillPick(name="Splunk", sources=[1]),
        ],
        education=[0],
        languages=[0],
        qualifications=[],
        portfolio=[0],
        stretches=[],
        why="Három évig támogattam felhasználókat. Rendszergazdaként fejlődnék.",
    )


def sample_contact() -> "Contact":
    from job_finder.cv.model import Contact

    return Contact(
        name="Teszt Elek",
        email="teszt@example.com",
        phone="+36 1 234 5678",
        place="Budapest",
        links=[],
        birth_date=None,
        driving_licence=None,
    )


def make_pdf(lines: Sequence[str]) -> bytes:
    """A one-page PDF with a text layer, written by hand (ASCII text only)."""
    text = " ".join(
        f"({line.replace('(', '').replace(')', '')}) Tj 0 -14 Td" for line in lines
    )
    stream = f"BT /F1 11 Tf 50 780 Td {text} ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842]"
            b" /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)
    out += b"startxref\n%d\n%%%%EOF\n" % xref
    return bytes(out)


CV_LINES = [
    "Teszt Elek - teszt@example.com - +36 1 234 5678",
    "Helpdesk munkatars, Pelda Kft., 2023-03 - jelenleg",
    "Felhasznalok tamogatasa, gepek telepitese, halozati hibak keresese",
    "Gyakornok, Minta Zrt., 2022 - 2023-02, leltar rendbetetele",
    "Teszt Egyetem, BSc mernokinformatikus, 2018 - 2022",
    "Linux kozephalado, Splunk, angol B2, Docker honeypot projekt 2024",
    "Celom: rendszergazda munkakor egy stabil, fejlodo csapatban Budapesten",
    "Erossegeim: pontossag, turelem, gyors tanulas, dokumentacio irasa",
]


def sample_tailored() -> "TailoredCV":
    """A made-up tailored CV, picked from sample_cv()."""
    from job_finder.cv.model import Language, School
    from job_finder.cv.tailored import (
        Stretch,
        TailoredCV,
        TailoredJob,
        TailoredProject,
        TailoredSkill,
    )

    return TailoredCV(
        summary="Helpdesk munkatárs, aki rendszergazdai szerepre készül.",
        experience=[
            TailoredJob(
                source=0,
                title="Helpdesk munkatárs",
                employer="Példa Kft.",
                place="Budapest",
                start="2023-03",
                end=None,
                current=True,
                bullets=["Felhasználókat támogattam", "Gépeket telepítettem"],
            )
        ],
        projects=[
            TailoredProject(
                source=0,
                name="Honeypot",
                tools=["Docker"],
                start="2024",
                end=None,
                description="Csapdaszerver a támadások megfigyelésére.",
            )
        ],
        skills=[
            TailoredSkill(name="Linux", level="intermediate", sources=[0]),
            TailoredSkill(name="Splunk", level=None, sources=[1]),
            TailoredSkill(name="Docker", level=None, sources=[]),
        ],
        education=[
            School(
                school="Teszt Egyetem",
                degree="BSc",
                field="Mérnökinformatikus",
                start="2018",
                end="2022",
            )
        ],
        languages=[Language(language="angol", level="B2")],
        qualifications=[],
        stretches=[Stretch(path="experience[0].bullets[1]", before="Gépek kezelése")],
    )


_AD_HU = (
    "Az Északi Teszt Kft. szoftverfejlesztő kollégát keres budapesti irodájába. "
    "A munka egy belső ügyfélkezelő rendszer fejlesztése és karbantartása, a csapat "
    "heti szinten egyeztet, és a feladatok kiosztása közösen történik. "
    "Feladatok: új funkciók tervezése és megvalósítása, hibák javítása, kódellenőrzés "
    "más fejlesztők munkáján, valamint az automatikus tesztek írása és karbantartása. "
    "Elvárások: legalább egy év tapasztalat Python nyelven, az SQL adatbázisok ismerete, "
    "a verziókezelés alapjai, és az, hogy önállóan is képes legyen dolgozni. "
    "Előny, ha korábban már dolgoztál webes alkalmazáson, vagy ismered a Docker "
    "használatát. Amit kínálunk: rugalmas munkaidő, heti két nap otthoni munkavégzés, "
    "tanulási keret, egészségbiztosítás és egy barátságos, segítőkész csapat. "
    "Jelentkezni a fényképes önéletrajzoddal lehet, a kiválasztás két fordulóban zajlik: "
    "először egy rövid beszélgetés, majd egy kis feladat megoldása közösen."
)

_AD_EN = (
    "Northern Example Ltd is looking for a software developer to join its office team. "
    "You will build and maintain an internal customer management system, and you will "
    "work with a small group that meets every week to plan and share the work. "
    "Tasks: design and build new features, fix bugs, review the code of other "
    "developers, and write and maintain automated tests for the whole system. "
    "Requirements: at least one year of experience with Python, a good knowledge of "
    "SQL databases, the basics of version control, and the ability to work on your own "
    "when needed. It is an advantage if you have worked on a web application before, "
    "or if you know how to use Docker. What we offer: flexible working hours, two "
    "days a week working from home, a learning budget, health insurance and a friendly "
    "team that likes to help. Applications are handled in two rounds: first a short "
    "conversation, then a small task that we solve together with you."
)


def sample_ad(lang: Literal["hu", "en"]) -> str:
    """A made-up job ad (at least 600 non-space characters) in Hungarian or English."""
    return _AD_HU if lang == "hu" else _AD_EN


def sample_png(grey: int = 128) -> bytes:
    """A valid 1x1 grey PNG: a made-up photo. Two greys make two different photos."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(kind + body)
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes([0, grey])))
        + chunk(b"IEND", b"")
    )
