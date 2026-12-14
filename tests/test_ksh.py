from job_finder.jobs import load_jobs
from job_finder.ksh import ksh_figure


def test_every_list_code_has_a_ksh_figure():
    for entry in load_jobs().values():
        if entry.feor is not None:
            assert ksh_figure(entry.feor) is not None, entry.id


def test_ksh_figure_reads_the_file():
    figure = ksh_figure("2152")
    assert figure is not None
    assert (figure.year, figure.monthly) == (2025, 937_570)
    assert figure.name == "Rendszergazda"


def test_unknown_or_missing_code_gives_none():
    assert ksh_figure("0000") is None
    assert ksh_figure(None) is None


def test_the_author_s_jobs_have_codes():
    jobs = load_jobs()
    assert jobs["system-administrator"].feor == "2152"
    assert jobs["it-support"].feor == "3142"


def test_every_job_the_author_searches_has_a_code():
    # My searches on the Asus, 2026-12-15 (docs/plan-salary-row.md)
    jobs = load_jobs()
    codes = {
        "security-analyst": "2159",
        "software-tester": "2149",
        "grc-specialist": "2521",
        "technical-support": "3142",
        "appliance-repairer": "7341",
        "operations-manager": "1329",
    }
    assert {job: jobs[job].feor for job in codes} == codes
