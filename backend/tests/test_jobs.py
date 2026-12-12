"""Open roles: location parsing, the three ATS parsers, sponsorship flags and the daily refresh."""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import func, select

from app.entities.seeds import load_seeds
from app.jobs import ats
from app.jobs.locations import countries_in, country_from_name, ordered
from app.jobs.refresh import STALE_AFTER, read_boards, refresh_jobs, sync_boards
from app.jobs.sponsorship import NOT_OFFERED, OFFERED, UNCLEAR, classify, html_to_text
from app.models import Job, JobBoard, utcnow
from tests.helpers import add_user


@pytest.mark.parametrize("text, want", [
    ("London, UK", "GB"),
    ("Seattle, San Francisco, New York City", "US"),
    ("Remote - US", "US"),
    ("US-Remote", "US"),
    ("Amsterdam, Netherlands; Berlin, Germany", "NL"),
    ("Copenhagen", "DK"),
    ("San Francisco, CA | New York, NY | London, United Kingdom", "GB,US"),
    ("Austin, TX", "US"),
    ("Irvine, CA", "US"),
    ("Cambridge, MA", "US"),  # not Cambridge, England
    ("Cambridge", "GB"),
    ("Manchester, NH", "US"),
    ("London, ON", ""),  # Ontario
    ("Toronto, CA, Canada", ""),
    ("Tbilisi, Georgia", ""),  # the country, not the state
    ("Dublin, Ireland", ""),
    ("Singapore", ""),
    ("Hybrid", ""),
    ("", ""),
])
def test_countries_in(text, want):
    assert ordered(countries_in(text)) == want


def test_country_from_name():
    assert country_from_name("United Kingdom") == "GB"
    assert country_from_name("Netherlands") == "NL"
    assert country_from_name("us") == "US"
    assert country_from_name("Germany") is None and country_from_name(None) is None


GREENHOUSE = {"jobs": [
    {"id": 1, "title": " Backend Engineer ", "absolute_url": "https://stripe.com/jobs/1",
     "location": {"name": "London, UK"}, "first_published": "2026-11-01T09:00:00-05:00",
     "departments": [{"name": "Engineering"}], "offices": []},
    {"id": 2, "title": "Solutions Engineer", "absolute_url": "https://stripe.com/jobs/2",
     "location": {"name": "Hybrid"}, "updated_at": "2026-11-02T00:00:00Z",
     "departments": [], "offices": [{"name": "Austin", "location": "Austin, TX, United States"}]},
    {"id": 3, "title": "Account Executive", "absolute_url": "https://stripe.com/jobs/3",
     "location": {"name": "Tokyo, Japan"}, "offices": []},
]}

ASHBY = {"jobs": [
    {"id": "a1", "title": "Research Engineer", "jobUrl": "https://jobs.ashbyhq.com/acme/a1",
     "location": "Remote", "isRemote": True, "workplaceType": "Remote", "isListed": True,
     "address": {"postalAddress": {"addressCountry": "United Kingdom"}}, "department": "Research",
     "secondaryLocations": [{"location": "Amsterdam", "address": None}],
     "publishedAt": "2026-11-19T11:41:47.810+00:00",
     "compensation": {"summaryComponents": [
         {"compensationType": "EquityCashValue", "minValue": None, "maxValue": None},
         {"compensationType": "Salary", "interval": "1 YEAR", "currencyCode": "GBP",
          "minValue": 90000, "maxValue": 120000.0}]}},
    {"id": "a2", "title": "Hidden", "jobUrl": "https://jobs.ashbyhq.com/acme/a2", "location": "London",
     "isListed": False},
]}

LEVER = [
    {"id": "l1", "text": "Software Engineer", "hostedUrl": "https://jobs.lever.co/acme/l1",
     "categories": {"location": "Denver, CO", "allLocations": ["Denver, CO", "Copenhagen"], "team": "Eng"},
     "country": "US", "workplaceType": "hybrid", "createdAt": 1786469891368,
     "salaryRange": {"min": 150000, "max": 190000, "currency": "USD", "interval": "per-year-salary"}},
    {"id": "l2", "text": "Office Manager", "hostedUrl": "https://jobs.lever.co/acme/l2",
     "categories": {"location": "Singapore"}, "country": "SG", "workplaceType": "onsite"},
]


def test_department_cost_centre_codes_are_dropped():
    gh = {"jobs": [dict(GREENHOUSE["jobs"][0], departments=[{"name": "2316 Marketing - Partner"}])]}
    assert ats.parse_greenhouse(gh)[0].department == "Marketing - Partner"


def test_parse_greenhouse():
    p = {x.external_id: x for x in ats.parse_greenhouse(GREENHOUSE)}
    assert (p["1"].title, p["1"].countries, p["1"].department) == ("Backend Engineer", {"GB"}, "Engineering")
    assert p["1"].posted_at.isoformat() == "2026-11-01T14:00:00+00:00"
    # "Hybrid" says how, not where: the office gives the city, and it's what we show.
    assert (p["2"].countries, p["2"].location, p["2"].workplace) == ({"US"}, "Austin, TX, United States", "hybrid")
    assert p["3"].countries == set()
    assert [x.external_id for x in ats.in_our_countries(p.values())] == ["1", "2"]


def test_parse_ashby():
    (p,) = ats.parse_ashby(ASHBY)  # unlisted postings are skipped
    assert p.countries == {"GB", "NL"} and p.workplace == "remote" and p.department == "Research"
    assert (p.salary_min, p.salary_max, p.salary_currency, p.salary_interval) == (90000, 120000.0, "GBP", "year")
    assert p.location == "Remote; Amsterdam"


def test_parse_lever():
    p1, p2 = ats.parse_lever(LEVER)
    assert p1.countries == {"US", "DK"} and p1.workplace == "hybrid" and p1.department == "Eng"
    assert (p1.salary_min, p1.salary_currency, p1.salary_interval) == (150000, "USD", "year")
    assert p1.posted_at.year == 2026
    assert p2.countries == set()
    assert ats.parse_lever({"ok": False}) == []  # an error object instead of a list


def test_board_urls():
    assert ats.board_url("greenhouse", "stripe").endswith("/boards/stripe/jobs?content=true")
    assert ats.board_url("lever", "tomtom", "eu").startswith("https://api.eu.lever.co/")
    with pytest.raises(ValueError):
        ats.board_url("workday", "x")


# -- refresh -------------------------------------------------------------------------------------


@pytest.fixture
def db(session_factory):
    with session_factory() as s:
        load_seeds(s)
        s.commit()
        yield s


BOARDS = [{"name": "Stripe", "ats": "greenhouse", "board": "stripe", "region": ""},
          {"name": "OpenAI", "ats": "ashby", "board": "openai", "region": ""},
          {"name": "Nobody Ltd", "ats": "lever", "board": "nobody", "region": ""}]


def fake_hub(pages: dict, fail: set = frozenset()):
    def handler(request: httpx.Request) -> httpx.Response:
        board = next(b for b in ("stripe", "openai") if f"/{b}" in request.url.path)
        if board in fail:
            return httpx.Response(503)
        return httpx.Response(200, json=pages[board])
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_seed_job_boards_all_match_seed_companies(db):
    report = sync_boards(db, read_boards())
    assert report.unmatched == [] and report.boards == len(read_boards()) > 50


def test_refresh_adds_updates_and_removes(db, monkeypatch):
    monkeypatch.setattr("app.jobs.refresh.read_boards", lambda: BOARDS)
    r = refresh_jobs(db, http=fake_hub({"stripe": GREENHOUSE, "openai": ASHBY}))
    assert (r.boards, r.ok, r.failed, r.unmatched) == (2, 2, 0, ["Nobody Ltd"])
    assert (r.listed, r.kept, r.added) == (4, 3, 3)
    job = db.scalars(select(Job).where(Job.external_id == "1")).one()
    first_seen = job.first_seen

    # Next day: job 2 filled, job 1 retitled.
    page = {"jobs": [dict(GREENHOUSE["jobs"][0], title="Senior Backend Engineer")]}
    r = refresh_jobs(db, http=fake_hub({"stripe": page, "openai": ASHBY}))
    assert (r.added, r.removed) == (0, 1)
    db.expire_all()
    job = db.scalars(select(Job).where(Job.external_id == "1")).one()
    assert job.title == "Senior Backend Engineer" and job.first_seen == first_seen
    assert job.countries == "GB" and db.scalar(select(func.count()).select_from(Job)) == 2


def test_failing_board_keeps_jobs_until_stale(db, monkeypatch):
    monkeypatch.setattr("app.jobs.refresh.read_boards", lambda: BOARDS[:1])
    refresh_jobs(db, http=fake_hub({"stripe": GREENHOUSE}))
    r = refresh_jobs(db, http=fake_hub({}, fail={"stripe"}))
    assert (r.failed, r.dropped_stale) == (1, 0) and "HTTP 503" in r.errors[0]
    assert db.scalar(select(func.count()).select_from(Job)) == 2  # yesterday's roles stay

    board = db.scalars(select(JobBoard)).one()
    board.last_ok_at = utcnow() - STALE_AFTER - timedelta(hours=1)
    db.commit()
    r = refresh_jobs(db, http=fake_hub({}, fail={"stripe"}))
    assert r.dropped_stale == 2 and db.scalar(select(func.count()).select_from(Job)) == 0


def test_board_removed_from_csv_takes_its_jobs(db, monkeypatch):
    monkeypatch.setattr("app.jobs.refresh.read_boards", lambda: BOARDS[:2])
    refresh_jobs(db, http=fake_hub({"stripe": GREENHOUSE, "openai": ASHBY}))
    monkeypatch.setattr("app.jobs.refresh.read_boards", lambda: BOARDS[1:2])
    refresh_jobs(db, http=fake_hub({"openai": ASHBY}))
    assert {b.board for b in db.scalars(select(JobBoard))} == {"openai"}
    assert db.scalar(select(func.count()).select_from(Job)) == 1


# -- sponsorship and relocation (what the posting says) -------------------------------------------


@pytest.mark.parametrize("text, verdict", [
    ("Visa sponsorship: We do sponsor visas!", OFFERED),
    ("✅ We can sponsor your visa.", OFFERED),
    ("✈️ Relocation support and visa sponsorship where applicable", OFFERED),
    ("Skilled Worker visa sponsorship is available for this role.", OFFERED),
    ("Unfortunately, we are unable to provide visa sponsorship for this role.", NOT_OFFERED),
    ("Toast will not sponsor applicants for work visas for this role.", NOT_OFFERED),
    ("Visa Sponsorship not offered for this role", NOT_OFFERED),
    ("This position is not eligible for visa sponsorship.", NOT_OFFERED),
    ("You must be work authorized in the United States without the need for new visa sponsorship.", NOT_OFFERED),
    ("This position requires authorization to work in the United States without employer sponsorship "
     "now or in the future.", NOT_OFFERED),
    ("Applicants for this position must hold the right to work in the UK.", NOT_OFFERED),
    ("Right to work: Valid and current right to work in the United Kingdom.", NOT_OFFERED),
    ("visa sponsorship or support is unavailable for this role", NOT_OFFERED),
    ("We are unable to support visa applications for internships.", NOT_OFFERED),
    # "U.S." must not split the sentence before the part that matters.
    ("Please note the Company may not be able to employ candidates who have work authorization related to "
     "certain U.S. visa categories, or support future H-1B sponsorship at this time.", NOT_OFFERED),
    # Company-wide perk vs. a line about this role: the role wins.
    ("Perks: relocation support and visa sponsorship where applicable.\n"
     "We're unable to offer visa sponsorship for this role.", NOT_OFFERED),
    ("We can sponsor visas in the UK.\nIn the US we cannot sponsor visas.", UNCLEAR),
    # US-persons-only roles can't be sponsored.
    ("To conform to U.S. Government export regulations, applicant must be a (i) U.S. citizen or national, "
     "(ii) U.S. lawful, permanent resident.", NOT_OFFERED),
    ("This position requires obtaining and maintaining a Top Secret Security Clearance.", NOT_OFFERED),
    ("The successful candidate must be able to submit documentation establishing U.S. Person status.", NOT_OFFERED),
    ("We hire regardless of race, national origin, citizenship or age.", None),  # EEO boilerplate
    ("There is no citizenship requirement.", None),
    # Not about visas at all.
    ("Cloudflare complies with export laws without sponsorship for an export license.", None),
    ("Build executive sponsorship across the C-suite.", None),
    ("Will you now or in the future require sponsorship?", None),  # an application question
    ("Familiarity with card networks (Visa, Mastercard).", None),
    ("", None),
])
def test_sponsorship_verdicts(text, verdict):
    got, note, _ = classify(text)
    assert got == verdict
    assert (note is None) == (verdict is None)


def test_sponsorship_note_is_the_deciding_sentence():
    _, note, _ = classify("We build payments. Unfortunately, we are unable to provide visa sponsorship. Apply now!")
    assert note == "Unfortunately, we are unable to provide visa sponsorship."


@pytest.mark.parametrize("text, relocation", [
    ("We use a hybrid model and offer relocation assistance to new employees.", True),
    ("✈️ We can help you relocate to the UK", True),
    ("This position is not eligible for relocation assistance.", False),
    ("Relocation assistance will not be provided for this role.", False),
    ("Must be willing to relocate.", False),
])
def test_relocation(text, relocation):
    assert classify(text)[2] is relocation


def test_html_to_text_handles_greenhouse_double_escaping():
    raw = "&lt;p&gt;Visa sponsorship: &lt;strong&gt;We do sponsor visas!&lt;/strong&gt;&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Perk&lt;/li&gt;&lt;/ul&gt;"
    assert html_to_text(raw) == "Visa sponsorship: We do sponsor visas!\nPerk"
    assert html_to_text(None) == ""


def test_parsers_carry_description_text():
    gh = {"jobs": [dict(GREENHOUSE["jobs"][0], content="&lt;p&gt;We can sponsor visas.&lt;/p&gt;")]}
    assert ats.parse_greenhouse(gh)[0].text == "We can sponsor visas."
    ashby = {"jobs": [dict(ASHBY["jobs"][0], descriptionPlain="Visa sponsorship is available.")]}
    assert ats.parse_ashby(ashby)[0].text == "Visa sponsorship is available."
    lever = [dict(LEVER[0], descriptionPlain="Intro.", lists=[{"text": "Perks", "content": "<li>Relocation support</li>"}],
                  additionalPlain="We are unable to provide visa sponsorship.")]
    text = ats.parse_lever(lever)[0].text
    assert "Perks\nRelocation support" in text and text.endswith("visa sponsorship.")


def test_refresh_stores_sponsorship(db, monkeypatch):
    monkeypatch.setattr("app.jobs.refresh.read_boards", lambda: BOARDS[:1])
    page = {"jobs": [dict(GREENHOUSE["jobs"][0],
                          content="&lt;p&gt;We offer relocation assistance. Visa sponsorship is available.&lt;/p&gt;")]}
    refresh_jobs(db, http=fake_hub({"stripe": page}))
    j = db.scalars(select(Job)).one()
    assert (j.sponsorship, j.sponsorship_note, j.relocation) == (OFFERED, "Visa sponsorship is available.", True)


def test_refresh_closes_saved_roles_and_clears_hidden(db, monkeypatch):

    from app.models import HiddenJob, SavedJob

    monkeypatch.setattr("app.jobs.refresh.read_boards", lambda: BOARDS[:1])
    refresh_jobs(db, http=fake_hub({"stripe": GREENHOUSE}))
    job = db.scalars(select(Job).where(Job.external_id == "2")).one()
    now = utcnow()
    add_user(db, "u1", "ada@example.com", "Ada", now)
    db.add(SavedJob(user_id="u1", job_id=job.id, company_id=job.company_id, title=job.title, company_name="Stripe",
                    url=job.url, created_at=now, updated_at=now))
    db.add(HiddenJob(user_id="u1", job_id=job.id, created_at=now))
    db.commit()

    # Next day job 2 is gone from the board.
    refresh_jobs(db, http=fake_hub({"stripe": {"jobs": [GREENHOUSE["jobs"][0]]}}))
    db.expire_all()
    saved = db.scalars(select(SavedJob)).one()
    assert (saved.job_id, saved.title) == (None, "Solutions Engineer")
    assert db.scalars(select(HiddenJob)).all() == []


def test_excerpt_and_role_classifier():
    from app.jobs.refresh import DESCRIPTION_MAX, _excerpt
    from app.jobs.roles import classify_role
    assert _excerpt("") is None and _excerpt("short") == "short"
    long = _excerpt("word " * 2000)
    assert len(long) <= DESCRIPTION_MAX + 1 and long.endswith("…")
    assert classify_role("Senior Software Engineer") == ("software", "senior")
    assert classify_role("Software Engineering Intern") == ("software", "intern")
    assert classify_role("Staff Product Manager, Payments") == ("product", "senior")
    assert classify_role("Engineering Manager, Platform") == ("software", "lead")
    assert classify_role("Graduate Product Designer") == ("design", "entry")



@pytest.mark.parametrize("text,want", [
    ("Sydney, New South Wales, Australia", set()),
    ("Newcastle, Australia", set()),
    ("London, Ontario, Canada", set()),
    ("Dublin, Ireland", set()),
    ("Cardiff, Wales", {"GB"}),
    ("Belfast, Northern Ireland", {"GB"}),
    ("Singapore; London", {"GB"}),
    ("Bangalore, India; Remote, United Kingdom", {"GB"}),
    ("Amsterdam, Netherlands; Berlin, Germany", {"NL"}),
])
def test_other_countries_dont_borrow_our_city_names(text, want):
    assert countries_in(text) == want


def test_indexnow_paths_match_the_site():
    from app.indexnow import job_path, slugify

    assert slugify("Senior Backend Engineer Stripe") == "senior-backend-engineer-stripe"
    assert slugify("Café & Co.") == "cafe-and-co"
    assert job_path(12, "Software Engineer - New Grad (2027 Start) - London", "Databricks") == \
        "/jobs/12-software-engineer-new-grad-2027-start-london-databricks"
    long = slugify("Principal Staff Distributed Systems Infrastructure Reliability Engineer Platform Team")
    assert len(long) <= 60 and not long.endswith("-")
