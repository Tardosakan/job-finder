import pytest

from job_finder.apply import (
    Route,
    apply_email,
    apply_route,
    email_draft,
    queue_order,
)


@pytest.mark.parametrize(
    ("text", "email"),
    [
        ("Önéletrajzát küldje a hr@minta.hu címre.", "hr@minta.hu"),
        ("Please send your CV to jobs@example.com.", "jobs@example.com"),
        ("Jelentkezés módja:\nallas@minta.hu", "allas@minta.hu"),
        ("Adatvédelmi kérdésekben: dpo@minta.hu", None),
        ("Questions about the role? Ask info@example.com", None),
        ("Contact: office@example.com", None),
        ("Nincs cím az egész hirdetésben, jelentkezz a gombbal.", None),
        (None, None),
        (
            "Adatkezelés: gdpr@minta.hu\nÖnéletrajzokat a karrier@minta.hu címre várjuk",
            "karrier@minta.hu",
        ),
    ],
)
def test_apply_email(text, email):
    assert apply_email(text) == email


@pytest.mark.parametrize(
    ("url", "email", "chosen", "route"),
    [
        ("https://www.profession.hu/allas/x-123", None, None, "quick"),
        ("https://www.linkedin.com/jobs/view/1", None, None, "quick"),
        ("https://boards.greenhouse.io/minta/jobs/1", None, None, "form"),
        ("https://minta.wd3.myworkdayjobs.com/x", None, None, "form"),
        ("https://www.profession.hu/allas/x-123", "hr@minta.hu", None, "email"),
        ("", None, None, "form"),
        ("https://notprofession.hu/x", None, None, "form"),
        ("https://www.profession.hu/allas/x-123", "hr@minta.hu", "form", "form"),
        ("https://boards.greenhouse.io/x", None, "quick", "quick"),
    ],
)
def test_apply_route(url, email, chosen, route):
    assert apply_route(url, email, chosen) == route


def test_email_draft_hungarian_with_why_and_sign_off():
    subject, body = email_draft(
        title="Rendszergazda",
        language="hu",
        why="Három évig támogattam felhasználókat Linuxon.",
        name="Minta Anna",
        sign_off="+36 30 123 4567",
    )
    assert subject == "Jelentkezés: Rendszergazda"
    assert body == (
        "Tisztelt Címzett!\n\n"
        "Jelentkezem a következő pozícióra: Rendszergazda. Az önéletrajzomat csatolom.\n\n"
        "Három évig támogattam felhasználókat Linuxon.\n\n"
        "Üdvözlettel:\nMinta Anna\n+36 30 123 4567"
    )


def test_email_draft_english_without_why():
    subject, body = email_draft(
        title="IT Support", language="en", why="", name="Anna", sign_off=""
    )
    assert subject == "Application: IT Support"
    assert body.endswith("please find my CV attached.\n\nKind regards,\nAnna")


def test_queue_puts_ready_jobs_first_quickest_route_first():
    rows: list[tuple[str, bool, Route]] = [
        ("a", False, "email"),
        ("b", True, "form"),
        ("c", True, "email"),
        ("d", True, "quick"),
        ("e", False, "quick"),
        ("f", True, "email"),
    ]
    order = queue_order(rows, ready=lambda r: r[1], route=lambda r: r[2])
    assert [r[0] for r in order] == ["c", "f", "d", "b", "a", "e"]
