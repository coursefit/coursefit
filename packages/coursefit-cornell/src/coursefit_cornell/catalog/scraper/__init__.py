"""Offline catalog scraper: saved program page -> candidate rules -> merged rule file.

Reads only browser-saved HTML (the catalog site blocks automated requests); never
fetches. Run by a maintainer, not by the service.
"""

from coursefit_cornell.catalog.scraper.candidate import CandidateRule
from coursefit_cornell.catalog.scraper.extract import scrape_program

__all__ = ["CandidateRule", "scrape_program"]
