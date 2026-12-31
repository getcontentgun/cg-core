"""The pictures of the templates. contentgun-assets draws one when somebody looks at it for the
first time, and it is kept until its bundle changes."""

import asyncio
import logging
import os
import shutil
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from app import assets
from app.config import Settings
from app.errors import ApiError, Refusal

logger = logging.getLogger(__name__)

FOLDER = "previews"
WAIT_S = 45.0


class Previews:
    """Draws one picture at a time, whoever asks: contentgun-assets draws two cards at once, and the
    other place is for those that somebody has asked for in a chat."""

    def __init__(self, config: Settings):
        self._config = config
        self._turn = asyncio.Lock()
        self._drawing: dict[Path, asyncio.Task[bytes]] = {}

    async def show(
        self, tenant: str, bundle: assets.TemplateBundle, name: str, body: Mapping[str, Any]
    ) -> bytes:
        """The picture of a render request. Who waits too long is sent away and finds it later."""
        path = _folder(self._config, tenant) / bundle.name / bundle.revision / f"{name}.png"
        kept = await asyncio.to_thread(_read, path)
        if kept is not None:
            return kept
        task = self._drawing.get(path)
        if task is None:
            task = asyncio.create_task(self._draw(path, tenant, body))
            self._drawing[path] = task
            task.add_done_callback(lambda done: self._finish(path, done))
        try:
            return await asyncio.wait_for(asyncio.shield(task), WAIT_S)
        except TimeoutError:
            raise ApiError(503, "The picture is not drawn yet.", {"Retry-After": "5"}) from None

    async def _draw(self, path: Path, tenant: str, body: Mapping[str, Any]) -> bytes:
        async with self._turn:
            picture = await assets.draw(tenant, body, self._config)
            try:
                await asyncio.to_thread(_keep, path, picture)
            except OSError as error:
                logger.warning("A picture cannot be kept: %s", error)
        logger.info("Drew a picture tenant=%s template=%s", tenant, body["template"])
        return picture

    def _finish(self, path: Path, task: asyncio.Task[bytes]) -> None:
        del self._drawing[path]
        # Everybody who has waited for it may be gone by now.
        error = None if task.cancelled() else task.exception()
        if isinstance(error, Refusal):
            logger.warning("No picture %s: %s", path.relative_to(self._config.data_dir), error)

    async def close(self) -> None:
        tasks = list(self._drawing.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def forget(tenant: str, config: Settings) -> None:
    """Deletes every picture of a tenant."""
    shutil.rmtree(_folder(config, tenant), ignore_errors=True)


def forget_others(tenants: Collection[str], config: Settings) -> None:
    """Deletes the pictures of every tenant but these."""
    folder = config.data_dir / FOLDER
    for entry in folder.iterdir() if folder.is_dir() else ():
        if entry.name not in tenants:
            forget(entry.name, config)


def _folder(config: Settings, tenant: str) -> Path:
    return config.data_dir / FOLDER / tenant


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _keep(path: Path, picture: bytes) -> None:
    """Stores a picture. The first one of a revision takes the place of all that older ones have."""
    if not path.parent.is_dir():
        shutil.rmtree(path.parent.parent, ignore_errors=True)
        path.parent.mkdir(parents=True)
    new = path.with_suffix(".new")
    new.write_bytes(picture)
    os.replace(new, path)
