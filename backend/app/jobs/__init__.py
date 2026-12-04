"""Open roles at companies that can sponsor, from their public ATS job-board APIs.

Companies publish these feeds themselves so others can list their jobs (Greenhouse's Job Board
API, Ashby's Job Postings API, Lever's Postings API): read-only, no key. We fetch each curated
board once a day with an honest user agent, keep only roles in countries we cover, and link to the
posting on the company's own board. Applications always happen there, never here.
"""
