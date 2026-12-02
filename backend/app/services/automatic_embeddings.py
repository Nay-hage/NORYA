import asyncio
import logging

from backend.app.core.config import (
    AUTOMATIC_EMBEDDING_QUEUE_SIZE,
    EMBEDDING_MODEL_NAME,
)
from backend.app.database.repository import (
    get_frame_embedding,
    save_or_update_frame_embedding,
)
from backend.app.services.embeddings import (
    embed_passage,
    validate_normalized_vector,
)
from backend.app.services.visual_memory_lock import visual_memory_lock
from backend.app.services.workload_executors import embedding_executor


logger = logging.getLogger(__name__)
_STOP = object()


def generate_frame_embedding(frame_id, description):
    with visual_memory_lock:
        existing = get_frame_embedding(frame_id)

    if (
        existing is not None
        and existing["source_text"] == description
        and existing["model_name"] == EMBEDDING_MODEL_NAME
    ):
        return False

    vector = embed_passage(description)
    validate_normalized_vector(vector)
    with visual_memory_lock:
        save_or_update_frame_embedding(
            frame_id,
            vector,
            description,
            EMBEDDING_MODEL_NAME,
        )
        return True


class AutomaticEmbeddingService:
    def __init__(
        self,
        queue_size=AUTOMATIC_EMBEDDING_QUEUE_SIZE,
        generator=generate_frame_embedding,
    ):
        if queue_size <= 0:
            raise ValueError("Automatic embedding queue size must be positive")

        self._queue_size = queue_size
        self._generator = generator
        self._queue = None
        self._worker = None
        self._accepting = False
        self._pending_frame_ids = set()

    async def start(self):
        if self._worker is not None and not self._worker.done():
            return

        self._queue = asyncio.Queue(maxsize=self._queue_size)
        self._pending_frame_ids.clear()
        self._accepting = True
        self._worker = asyncio.create_task(self._run())

    async def enqueue(self, frame_id, description):
        if not description or not description.strip():
            return False

        if self._worker is None or self._worker.done():
            await self.start()

        if not self._accepting:
            return False

        if frame_id in self._pending_frame_ids:
            return False

        try:
            self._queue.put_nowait((frame_id, description))
        except asyncio.QueueFull:
            logger.warning(
                "Automatic embedding queue is full; frame %s was not queued",
                frame_id,
            )
            return False

        self._pending_frame_ids.add(frame_id)
        return True

    async def wait_until_idle(self):
        if self._queue is not None:
            await self._queue.join()

    async def shutdown(self):
        if self._worker is None:
            return

        self._accepting = False
        await self._queue.join()
        await self._queue.put(_STOP)
        await self._worker
        self._worker = None
        self._queue = None
        self._pending_frame_ids.clear()

    async def _run(self):
        while True:
            item = await self._queue.get()
            try:
                if item is _STOP:
                    return

                frame_id, description = item
                await embedding_executor.run(
                    self._generator,
                    frame_id,
                    description,
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception(
                    "Automatic embedding failed for frame %s",
                    item[0],
                )
            finally:
                if item is not _STOP:
                    self._pending_frame_ids.discard(item[0])
                self._queue.task_done()


automatic_embedding_service = AutomaticEmbeddingService()


def get_automatic_embedding_service():
    return automatic_embedding_service
