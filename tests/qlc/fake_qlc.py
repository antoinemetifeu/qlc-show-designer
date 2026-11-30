"""Faux serveur QLC+ (interface web) pour les tests : WebSocket + /loadProject."""

import asyncio

from aiohttp import WSMsgType, web


class FakeQlc:
    def __init__(self) -> None:
        self.port: int = 0
        self.functions: dict[int, str] = {}
        self.status: dict[int, str] = {}
        self.last_project: bytes | None = None
        self.project_loaded = False
        self.load_delay = 0.5
        self.load_status = 200
        """HTTP status answered by /loadProject."""
        self.events: list[str] = []
        self.sticky: set[int] = set()
        """Function ids that ignore stop requests (a misbehaving QLC+)."""
        self._runner: web.AppRunner | None = None
        self._tasks: set[asyncio.Task] = set()

    async def start(self) -> None:
        app = web.Application()
        app.router.add_get("/qlcplusWS", self._ws)
        app.router.add_post("/loadProject", self._load)
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        site = web.TCPSite(self._runner, "127.0.0.1", 0)
        await site.start()
        self.port = site._server.sockets[0].getsockname()[1]  # type: ignore[union-attr]

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        if self._runner is not None:
            await self._runner.cleanup()

    async def _load(self, request: web.Request) -> web.Response:
        self.last_project = await request.read()
        if self.load_status != 200:
            return web.Response(status=self.load_status, text="error")
        self.events.append("load")
        self.project_loaded = False

        async def finish() -> None:
            await asyncio.sleep(self.load_delay)
            self.project_loaded = True

        task = asyncio.create_task(finish())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return web.Response(text="<html><body>OK</body></html>", content_type="text/html")

    async def _ws(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            parts = msg.data.split("|")
            if len(parts) < 2 or parts[0] != "QLC+API":
                continue
            cmd, args = parts[1], parts[2:]
            # Diffusion non sollicitée, comme le vrai QLC+ : à ignorer par le client.
            await ws.send_str("1|FUNCTION|0|Stopped")
            if cmd == "isProjectLoaded":
                await ws.send_str(f"QLC+API|{cmd}|{'true' if self.project_loaded else 'false'}")
            elif cmd == "getFunctionsList":
                body = "|".join(f"{i}|{n}" for i, n in self.functions.items())
                await ws.send_str(f"QLC+API|{cmd}|{body}" if body else f"QLC+API|{cmd}|")
            elif cmd == "getFunctionStatus":
                st = self.status.get(int(args[0]), "Stopped")
                await ws.send_str(f"QLC+API|{cmd}|{st}")
            elif cmd == "setFunctionStatus":
                fid, on = int(args[0]), args[1] == "1"
                self.events.append(f"{'start' if on else 'stop'}:{fid}")
                if on or fid not in self.sticky:
                    self.status[fid] = "Running" if on else "Stopped"
        return ws
