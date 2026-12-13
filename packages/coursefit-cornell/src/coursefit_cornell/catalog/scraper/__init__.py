"""Offline catalog scraper: saved program page -> candidate rules -> merged rule file.

Reads only browser-saved HTML (the catalog site blocks automated requests); never
fetches. Run by a maintainer, not by the service.
"""

from coursefit_cornell.catalog.scraper.candidate import CandidateRule
from coursefit_cornell.catalog.scraper.extract import scrape_program
from coursefit_cornell.catalog.scraper.merge import (
    MergeReport,
    OrphanedReviewItem,
    merge_candidates,
)
from coursefit_cornell.catalog.scraper.run import read_saved_page, scrape_into_file

__all__ = [
    "CandidateRule",
    "MergeReport",
    "OrphanedReviewItem",
    "merge_candidates",
    "read_saved_page",
    "scrape_into_file",
    "scrape_program",
]
