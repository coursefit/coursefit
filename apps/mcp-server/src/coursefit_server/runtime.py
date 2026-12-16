"""``ServerRuntime``: per-instance state (NFR Design P4, P7).

- One event loop per Lambda instance (``instance_loop``), shared with the job handlers.
- A keeper task holds the SDK session manager open for the instance's life; stateless mode
  keeps no sessions, so nothing depends on it while Lambda freezes the instance.
- Services are built once, on the first tool call that needs them (``LazyServices``).
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

import httpx

from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.roster import PostgresRosterRepository
from coursefit_planning import PlanningServices
from coursefit_platform import Platform
from coursefit_platform.db.secrets import SecretStr
from coursefit_recommend import OpenRouterGateway
from coursefit_server import errors as _errors  # noqa: F401  (registers the error mappings)
from coursefit_server.app import build_app
from coursefit_server.http.gate import HttpGate
from coursefit_server.logging_bridge import install_sdk_log_bridge
from coursefit_server.settings import ModelSettings
from coursefit_server.tools.dispatch import ServicesProvider, ToolDispatcher
from coursefit_server.tools.registry import ToolServices

T = TypeVar("T")

_loop: asyncio.AbstractEventLoop | None = None


def instance_loop() -> asyncio.AbstractEventLoop:
    """The instance's one event loop (U1 T-3, H2)."""
    global _loop
    if _loop is None or _loop.is_closed():
        _loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_loop)
    return _loop


def run_on_instance_loop(coro: Awaitable[T]) -> T:
    async def wrap() -> T:
        return await coro

    return instance_loop().run_until_complete(wrap())


class LazyServices:
    """Builds ``ToolServices`` once; concurrent first calls wait for the same build."""

    def __init__(self, factory: Callable[[], Awaitable[ToolServices]]) -> None:
        self._factory = factory
        self._value: ToolServices | None = None
        self._lock: asyncio.Lock | None = None

    async def __call__(self) -> ToolServices:
        if self._value is None:
            if self._lock is None:
                self._lock = asyncio.Lock()
            async with self._lock:
                if self._value is None:
                    self._value = await self._factory()
        return self._value


def build_services(
    platform: Platform,
    api_key: SecretStr,
    models: ModelSettings,
    *,
    http: httpx.AsyncClient | None = None,
) -> ToolServices:
    """Catalog (fail closed on a bad file), roster, gateway and U5's services."""
    catalog = FileRuleCatalog.from_file(models.rules_path)
    gateway = OpenRouterGateway(
        http or httpx.AsyncClient(),
        api_key=api_key.get_secret_value(),
        primary_model=models.primary_model,
        fallback_model=models.fallback_model,
    )
    roster = PostgresRosterRepository(platform.db)
    planning = PlanningServices.build(platform.plans, roster, catalog, gateway)
    return ToolServices(planning=planning, catalog=catalog)


class ServerRuntime:
    def __init__(
        self,
        platform: Platform,
        services: ServicesProvider,
        *,
        host: str = "127.0.0.1",
        gate_begins_invocation: bool = True,
    ) -> None:
        install_sdk_log_bridge()
        self.platform = platform
        dispatcher = ToolDispatcher(platform.access, services)
        self.app: HttpGate
        self.app, self._manager = build_app(
            dispatcher,
            platform.access,
            host=host,
            before_request=platform.begin_invocation if gate_begins_invocation else None,
        )
        self._keeper: asyncio.Task[Any] | None = None
        self._ready: asyncio.Event | None = None
        self._stop: asyncio.Event | None = None

    async def start(self) -> None:
        """Start the session manager once, in a keeper task on the current loop."""
        if self._keeper is not None:
            return
        self._ready, self._stop = asyncio.Event(), asyncio.Event()
        ready, stop = self._ready, self._stop

        async def keeper() -> None:
            async with self._manager.run():
                ready.set()
                await stop.wait()

        self._keeper = asyncio.get_running_loop().create_task(keeper())
        await ready.wait()

    async def stop(self) -> None:
        """For tests and local shutdown; Lambda never calls it."""
        if self._keeper is not None and self._stop is not None:
            self._stop.set()
            await self._keeper
            self._keeper = None
