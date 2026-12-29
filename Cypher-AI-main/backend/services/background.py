"""Lightweight in-process background task manager.

Use this for work that must not run inside a request, such as large
biological processing, graph construction, or machine learning inference.
It is not a replacement for a distributed queue; it keeps the API ready
for one and gives bounded, tracked background execution in one process.
"""
import asyncio
import logging
from typing import Any, Awaitable, Callable

logger = logging.getLogger("backend.background")


class BackgroundTaskManager:
    """Run bounded background coroutines and track their lifecycle."""

    def __init__(self, max_concurrent: int = 2) -> None:
        self.max_concurrent = max(1, int(max_concurrent))
        self._loop: asyncio.AbstractEventLoop | None = None
        self._semaphore: asyncio.Semaphore | None = None
        self._tasks: set[asyncio.Task] = set()

    def _ensure_loop_state(self, loop: asyncio.AbstractEventLoop) -> asyncio.Semaphore:
        if self._loop is not loop or self._semaphore is None:
            self._loop = loop
            self._semaphore = asyncio.Semaphore(self.max_concurrent)
            self._tasks = {
                task
                for task in self._tasks
                if not task.done()
            }
        return self._semaphore

    def submit(
        self,
        name: str,
        coro_factory: Callable[[], Awaitable[Any]],
    ) -> asyncio.Task:
        """Schedule a background coroutine and return its task.

        Call this from an async request or service. The coroutine runs after
        the response can be sent. Concurrency is bounded.
        """
        loop = asyncio.get_running_loop()
        semaphore = self._ensure_loop_state(loop)

        async def runner() -> Any:
            async with semaphore:
                logger.info("Background task started name=%s", name)
                try:
                    result = await coro_factory()
                except asyncio.CancelledError:
                    logger.info("Background task cancelled name=%s", name)
                    raise
                except Exception as exc:
                    logger.error(
                        "Background task failed name=%s error=%s",
                        name,
                        type(exc).__name__,
                    )
                    raise
                logger.info("Background task finished name=%s", name)
                return result

        task = asyncio.create_task(runner(), name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    @property
    def pending_count(self) -> int:
        return sum(1 for task in self._tasks if not task.done())

    async def shutdown(self, timeout: float = 5.0) -> None:
        """Cancel pending tasks and wait briefly for them to stop."""
        pending = [task for task in self._tasks if not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.wait(pending, timeout=timeout)
        self._tasks.clear()


_manager = BackgroundTaskManager()


def get_background_manager() -> BackgroundTaskManager:
    """Return the shared background task manager."""
    return _manager


async def shutdown_background_tasks() -> None:
    """Cancel tracked background tasks during application shutdown."""
    await _manager.shutdown()
