"""Asks public DNS servers which domains still exist."""
import asyncio
import secrets
import struct

# Servers that don't block anything themselves, as a blocked name would look like a dead one
SERVERS = ("1.1.1.1", "8.8.8.8")
PORT = 53
QUERIES_PER_SECOND = 800  # over all servers, well under what each allows
ATTEMPTS = 3  # each at the next server
TIMEOUT = 3
NO_ERROR, SERVER_FAILURE, NO_SUCH_DOMAIN = 0, 2, 3


def build_query(number: int, name: str) -> bytes:
    labels = b"".join(bytes([len(label)]) + label.encode() for label in name.split("."))
    return struct.pack(">HHHHHH", number, 0x0100, 1, 0, 0, 0) + labels + b"\0" + struct.pack(">HH", 1, 1)


class Client(asyncio.DatagramProtocol):
    """One connection to one server. Answers are matched by their number and the name they repeat."""

    def __init__(self):
        self.waiting: dict[int, tuple[bytes, asyncio.Future]] = {}

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        if len(data) < 12:
            return
        number, flags = struct.unpack(">HH", data[:4])
        question, future = self.waiting.get(number, (None, None))
        if future and not future.done() and flags & 0x8000 and data[12:12 + len(question)].lower() == question:
            future.set_result(flags & 0xF)

    def error_received(self, exc):
        pass  # the query times out and is tried again

    async def ask(self, name: str) -> int | None:
        number = secrets.randbelow(65536)
        while number in self.waiting:
            number = secrets.randbelow(65536)
        query = build_query(number, name)
        future = asyncio.get_running_loop().create_future()
        self.waiting[number] = (query[12:], future)
        try:
            self.transport.sendto(query)
            return await asyncio.wait_for(future, TIMEOUT)
        except TimeoutError:
            return None
        finally:
            del self.waiting[number]


async def check_all(names: list[str]) -> dict[str, bool]:
    """Whether each name exists. Names that no server gave a clear answer for are left out."""
    loop = asyncio.get_running_loop()
    clients = [
        (await loop.create_datagram_endpoint(Client, remote_addr=(server, PORT)))[1] for server in SERVERS
    ]
    exists: dict[str, bool] = {}
    turn = asyncio.Lock()
    next_time = loop.time()

    async def wait_for_turn():
        nonlocal next_time
        async with turn:
            next_time = max(next_time, loop.time() - 0.1) + 1 / QUERIES_PER_SECOND
            delay = next_time - loop.time()
        if delay > 0:
            await asyncio.sleep(delay)

    async def worker(queue):
        for position, name in queue:
            failures = 0
            for attempt in range(ATTEMPTS):
                await wait_for_turn()
                answer = await clients[(position + attempt) % len(clients)].ask(name)
                if answer in (NO_ERROR, NO_SUCH_DOMAIN):
                    exists[name] = answer == NO_ERROR
                    break
                failures += answer == SERVER_FAILURE
            else:
                if failures == ATTEMPTS:
                    exists[name] = False

    queue = iter(enumerate(names))
    await asyncio.gather(*(worker(queue) for _ in range(QUERIES_PER_SECOND)))
    for client in clients:
        client.transport.close()
    return exists
