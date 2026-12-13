"""The one U1 object per Lambda instance (NFR Design Q9; logical-components.md, Platform).

U6 builds it once at startup and passes it to services. There is no global instance, so
tests can build as many as they need. ``begin_invocation`` must run first in every
invocation, on the instance's one event loop (T-3, confirmed by Uday).
"""

from coursefit_platform.access.service import Access, PostgresAccess
from coursefit_platform.db.database import Database
from coursefit_platform.db.secrets import SecretsProvider
from coursefit_platform.plans.postgres import PlanRepository, PostgresPlanRepository
from coursefit_platform.settings import PlatformSettings


class Platform:
    def __init__(self, *, access: Access, plans: PlanRepository, db: Database | None) -> None:
        self.access = access
        self.plans = plans
        self._db = db

    @classmethod
    def create(cls, settings: PlatformSettings) -> "Platform":
        """Build the instance's objects. Synchronous: nothing connects until the first invocation."""
        db = Database(
            SecretsProvider(settings.db_secret_arn, settings.aws_region),
            profile="migrator" if settings.migrator else "request",
        )
        return cls(access=PostgresAccess(db), plans=PostgresPlanRepository(db), db=db)

    @classmethod
    def for_database(cls, db: Database) -> "Platform":
        """Build on an existing ``Database`` (tests against a disposable Postgres, local tools)."""
        return cls(access=PostgresAccess(db), plans=PostgresPlanRepository(db), db=db)

    @classmethod
    def for_tests(cls, *, plans: PlanRepository, access: Access) -> "Platform":
        """No database: for example ``InMemoryPlanRepository()`` and ``FakeAccess(...)``."""
        return cls(access=access, plans=plans, db=None)

    @property
    def db(self) -> Database:
        if self._db is None:
            raise RuntimeError("this Platform was built for tests and has no database")
        return self._db

    async def begin_invocation(self) -> None:
        """Check or reopen the connection on the running loop. Call first in every invocation."""
        if self._db is not None:
            await self._db.ensure_ready()
