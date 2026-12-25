"""Event bus abstraction for the real-time payment pipeline.

The blueprint routes every payment through a durable event log (Kafka) before
it is scored. Building on that, the codebase only ever talks to the small
:class:`EventBus` interface here:

* :class:`MemoryBus` -- a pure-asyncio in-process bus. It is the default and
  needs no external services, so the platform runs anywhere.
* :class:`KafkaBus` -- publishes/consumes through ``aiokafka``. The import is
  lazy and fully guarded: if the package or the broker is missing the bus
  transparently degrades to an internal :class:`MemoryBus` and logs a warning,
  and it never crashes the caller.

``get_bus(settings)`` picks the implementation from ``settings.bus_backend``.
Both implementations expose an async ``publish(topic, event)`` and an async
``subscribe()`` iterator yielding ``(topic, event)`` pairs.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

logger = logging.getLogger(__name__)

_QUEUE_MAXSIZE = 5_000


class EventBus:
    """Minimal async pub/sub interface shared by every backend."""

    def __init__(self, topic: str) -> None:
        self.topic = topic

    async def publish(self, topic: str, event: dict) -> None:  # pragma: no cover - abstract
        raise NotImplementedError

    def subscribe(self) -> AsyncIterator[tuple[str, dict]]:  # pragma: no cover - abstract
        raise NotImplementedError

    async def close(self) -> None:  # pragma: no cover - abstract
        return None


class MemoryBus(EventBus):
    """Pure-asyncio, in-process fan-out bus (default implementation)."""

    def __init__(self, topic: str) -> None:
        super().__init__(topic)
        # topic -> set of subscriber queues
        self._subscribers: dict[str, set[asyncio.Queue]] = {}
        self._lock = asyncio.Lock()

    async def publish(self, topic: str, event: dict) -> None:
        """Deliver ``event`` to every subscriber of ``topic``."""
        async with self._lock:
            queues = list(self._subscribers.get(topic, ()))
        for queue in queues:
            try:
                queue.put_nowait((topic, event))
            except asyncio.QueueFull:  # slow consumer: drop rather than block
                logger.warning("MemoryBus subscriber queue full on %s; dropping event", topic)

    async def subscribe(self, topic: str | None = None) -> AsyncIterator[tuple[str, dict]]:
        """Yield ``(topic, event)`` pairs for ``topic`` (defaults to the bus topic)."""
        sub_topic = topic or self.topic
        queue: asyncio.Queue = asyncio.Queue(maxsize=_QUEUE_MAXSIZE)
        async with self._lock:
            self._subscribers.setdefault(sub_topic, set()).add(queue)
        logger.debug("MemoryBus subscriber attached to %s", sub_topic)
        try:
            while True:
                yield await queue.get()
        finally:
            async with self._lock:
                subs = self._subscribers.get(sub_topic)
                if subs is not None:
                    subs.discard(queue)
            logger.debug("MemoryBus subscriber detached from %s", sub_topic)

    async def close(self) -> None:
        async with self._lock:
            self._subscribers.clear()


class KafkaBus(EventBus):
    """Kafka-backed bus using ``aiokafka`` -- degrades to :class:`MemoryBus`.

    The Kafka client is imported and connected lazily on first use. Any failure
    (missing package, unreachable broker, send error) permanently falls back to
    an internal :class:`MemoryBus` so downstream consumers keep receiving events.
    """

    def __init__(self, bootstrap: str, topic: str) -> None:
        super().__init__(topic)
        self.bootstrap = bootstrap
        self._producer: Any | None = None
        self._consumer: Any | None = None
        self._fallback: MemoryBus | None = None
        self._init_lock = asyncio.Lock()
        self._ready = False

    async def _ensure_producer(self) -> None:
        if self._ready or self._fallback is not None:
            return
        async with self._init_lock:
            if self._ready or self._fallback is not None:
                return
            try:
                from aiokafka import AIOKafkaProducer  # type: ignore import-not-found
            except Exception as exc:  # noqa: BLE001 - package absent
                logger.warning(
                    "aiokafka not available (%s); KafkaBus falling back to in-process MemoryBus",
                    exc,
                )
                self._fallback = MemoryBus(self.topic)
                return
            try:
                producer = AIOKafkaProducer(bootstrap_servers=self.bootstrap)
                await asyncio.wait_for(producer.start(), timeout=3.0)
                self._producer = producer
                self._ready = True
                logger.info("KafkaBus connected to %s (topic=%s)", self.bootstrap, self.topic)
            except Exception as exc:  # noqa: BLE001 - broker unreachable
                logger.warning(
                    "Kafka broker %s unreachable (%s); KafkaBus falling back to in-process MemoryBus",
                    self.bootstrap,
                    exc,
                )
                self._fallback = MemoryBus(self.topic)

    async def publish(self, topic: str, event: dict) -> None:
        await self._ensure_producer()
        if self._fallback is not None:
            await self._fallback.publish(topic, event)
            return
        try:
            payload = json.dumps(event, default=str).encode("utf-8")
            await self._producer.send_and_wait(topic or self.topic, payload)
        except Exception as exc:  # noqa: BLE001 - never crash the pipeline
            logger.warning("Kafka publish failed (%s); switching to MemoryBus", exc)
            self._fallback = MemoryBus(self.topic)
            await self._fallback.publish(topic, event)

    async def subscribe(self, topic: str | None = None) -> AsyncIterator[tuple[str, dict]]:
        sub_topic = topic or self.topic
        await self._ensure_producer()
        if self._fallback is not None:
            async for item in self._fallback.subscribe(sub_topic):
                yield item
            return
        try:
            from aiokafka import AIOKafkaConsumer  # type: ignore import-not-found

            consumer = AIOKafkaConsumer(
                sub_topic,
                bootstrap_servers=self.bootstrap,
                auto_offset_reset="latest",
                enable_auto_commit=True,
                group_id="upi-fraud-platform",
            )
            await asyncio.wait_for(consumer.start(), timeout=3.0)
            self._consumer = consumer
        except Exception as exc:  # noqa: BLE001
            logger.warning("Kafka consumer failed (%s); falling back to MemoryBus", exc)
            self._fallback = MemoryBus(self.topic)
            async for item in self._fallback.subscribe(sub_topic):
                yield item
            return
        try:
            async for message in consumer:
                try:
                    event = json.loads(message.value.decode("utf-8"))
                except Exception:  # noqa: BLE001 - skip malformed records
                    logger.warning("Skipping undecodable Kafka record on %s", sub_topic)
                    continue
                yield (message.topic, event)
        finally:
            try:
                await consumer.stop()
            except Exception:  # noqa: BLE001
                pass

    async def close(self) -> None:
        for client in (self._producer, self._consumer):
            if client is not None:
                try:
                    await client.stop()
                except Exception:  # noqa: BLE001
                    pass
        if self._fallback is not None:
            await self._fallback.close()


def get_bus(settings) -> EventBus:
    """Return the event bus selected by ``settings.bus_backend``."""
    backend = (getattr(settings, "bus_backend", "memory") or "memory").lower()
    topic = getattr(settings, "kafka_topic", "upi.payments")
    if backend == "kafka":
        return KafkaBus(getattr(settings, "kafka_bootstrap", "localhost:9092"), topic)
    return MemoryBus(topic)
