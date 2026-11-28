"""Tiny publish/subscribe hub that fans live alerts out to every connected WebSocket."""
import asyncio


class Hub:
    def __init__(self) -> None:
        self.subscribers: set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=1000)
        self.subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.subscribers.discard(q)

    async def publish(self, message: dict) -> None:
        for q in list(self.subscribers):
            if q.full():
                try:
                    q.get_nowait()  # drop the oldest so slow clients never block ingestion
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(message)


hub = Hub()
