"""Bridge to the QLC+ 5 web interface (WebSocket /qlcplusWS and POST /loadProject)."""

import asyncio
import os
from dataclasses import dataclass

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidHandshake, WebSocketException

_POLL_INTERVAL = 0.25


class QlcUnavailable(Exception):
    """QLC+ is unreachable (not running, started without -w, or port used by something else)."""


@dataclass(frozen=True)
class FunctionInfo:
    id: int
    name: str


def parse_functions(tokens: list[str]) -> list[FunctionInfo]:
    """Split `id|name|id|name...` while tolerating `|` inside names.

    A pair only starts on a fully numeric token followed by a name;
    any other token is attached to the previous name.
    """
    if tokens and tokens[-1] == "":
        tokens = tokens[:-1]
    result: list[FunctionInfo] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if not (tok.isascii() and tok.isdigit()) or i + 1 >= len(tokens):
            if result:  # orphan token: part of the previous name
                last = result.pop()
                result.append(FunctionInfo(last.id, f"{last.name}|{tok}"))
            i += 1
            continue
        name = tokens[i + 1]
        i += 2
        # Following tokens belong to the name as long as they do not form
        # the start of a pair (numeric followed by another token).
        while i < len(tokens) and not (
            tokens[i].isascii() and tokens[i].isdigit() and i + 1 < len(tokens)
        ):
            name += f"|{tokens[i]}"
            i += 1
        result.append(FunctionInfo(int(tok), name))
    return result


class QlcBridge:
    def __init__(self, host: str = "127.0.0.1", port: int = 9999, timeout: float = 5.0):
        self.host = host
        self.port = port
        self.timeout = timeout

    @classmethod
    def from_env(cls) -> "QlcBridge":
        raw_port = os.environ.get("LUMIERE_QLC_PORT", "").strip() or "9999"
        try:
            port = int(raw_port)
            if not 0 < port < 65536:
                raise ValueError
        except ValueError:
            raise QlcUnavailable(
                f"LUMIERE_QLC_PORT must be a port number between 1 and 65535, got '{raw_port}'."
            ) from None
        return cls(host=os.environ.get("LUMIERE_QLC_HOST", "127.0.0.1"), port=port)

    def _unavailable(self) -> QlcUnavailable:
        return QlcUnavailable(
            f"QLC+ is not answering on {self.host}:{self.port}. "
            "Start QLC+ with the -w option (web access enabled)."
        )

    async def _command(self, cmd: str, *args: object, reply: bool = True) -> list[str]:
        """Send `QLC+API|cmd|args...` and return the values of the reply."""
        message = "|".join(["QLC+API", cmd, *(str(a) for a in args)])
        prefix = f"QLC+API|{cmd}"
        try:
            async with asyncio.timeout(self.timeout):
                async with connect(
                    f"ws://{self.host}:{self.port}/qlcplusWS",
                    open_timeout=self.timeout,
                    close_timeout=1,
                ) as ws:
                    await ws.send(message)
                    if not reply:
                        return []
                    async for raw in ws:
                        text = raw.decode() if isinstance(raw, bytes) else raw
                        if text == prefix:
                            return []
                        if text.startswith(prefix + "|"):
                            return text[len(prefix) + 1 :].split("|")
                        # unsolicited broadcast: ignored
                    raise self._unavailable()
        except (OSError, TimeoutError, InvalidHandshake, WebSocketException) as exc:
            raise self._unavailable() from exc

    async def ping(self) -> bool:
        try:
            await self._command("isProjectLoaded")
        except QlcUnavailable:
            return False
        return True

    async def _is_loaded(self) -> bool:
        return (await self._command("isProjectLoaded"))[0] == "true"

    async def load_project(self, xml: bytes, wait: float = 30.0) -> None:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"http://{self.host}:{self.port}/loadProject", content=xml
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise QlcUnavailable(
                f"QLC+ refused the project (HTTP {exc.response.status_code}). QLC+ is running, so this is not a "
                "-w problem: the project may be invalid or QLC+ may be busy; check that it opens in QLC+, then retry."
            ) from exc
        except httpx.HTTPError as exc:
            raise self._unavailable() from exc
        try:
            async with asyncio.timeout(wait):
                # /loadProject answers immediately; loading is asynchronous.
                while not await self._is_loaded():
                    await asyncio.sleep(_POLL_INTERVAL)
        except TimeoutError:
            raise TimeoutError(
                f"QLC+ did not finish loading the project after {wait:g} s."
            ) from None

    async def list_functions(self) -> list[FunctionInfo]:
        return parse_functions(await self._command("getFunctionsList"))

    async def set_function_running(self, function_id: int, running: bool) -> None:
        await self._command(
            "setFunctionStatus", function_id, 1 if running else 0, reply=False
        )

    async def get_function_status(self, function_id: int) -> str:
        values = await self._command("getFunctionStatus", function_id)
        return values[0] if values else "Undefined"

    async def stop_all(self, wait: float = 3.0) -> int:
        """Stop every running function and wait until none is; return how many were running.

        QLC+ 5.3.1 can crash when a project is loaded while a Show is running. Never raises on
        timeout: the caller goes on after `wait` seconds.
        """
        functions = await self.list_functions()
        statuses = await asyncio.gather(*(self.get_function_status(f.id) for f in functions))
        running = [f.id for f, st in zip(functions, statuses) if st == "Running"]
        count = len(running)
        if not running:
            return 0
        for fid in running:
            await self.set_function_running(fid, False)
        try:
            async with asyncio.timeout(wait):
                while running:
                    await asyncio.sleep(_POLL_INTERVAL / 2)
                    states = await asyncio.gather(*(self.get_function_status(i) for i in running))
                    running = [i for i, st in zip(running, states) if st == "Running"]
        except TimeoutError:
            pass
        return count
