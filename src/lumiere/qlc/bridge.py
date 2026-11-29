"""Pont vers l'interface web de QLC+ 5 (WebSocket /qlcplusWS et POST /loadProject)."""

import asyncio
import os
from dataclasses import dataclass

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidHandshake, WebSocketException

_POLL_INTERVAL = 0.25


class QlcUnavailable(Exception):
    """QLC+ est injoignable (non lancé, lancé sans -w, port occupé par autre chose)."""


@dataclass(frozen=True)
class FunctionInfo:
    id: int
    name: str


def parse_functions(tokens: list[str]) -> list[FunctionInfo]:
    """Découpe `id|nom|id|nom…` en tolérant les `|` dans les noms.

    Une paire ne démarre que sur un jeton entièrement numérique suivi d'un nom ;
    tout autre jeton est rattaché au nom précédent.
    """
    if tokens and tokens[-1] == "":
        tokens = tokens[:-1]
    result: list[FunctionInfo] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if not (tok.isascii() and tok.isdigit()) or i + 1 >= len(tokens):
            if result:  # jeton orphelin : fait partie du nom précédent
                last = result.pop()
                result.append(FunctionInfo(last.id, f"{last.name}|{tok}"))
            i += 1
            continue
        name = tokens[i + 1]
        i += 2
        # Les jetons suivants appartiennent au nom tant qu'ils ne forment pas
        # un début de paire (numérique suivi d'un autre jeton).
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
        return cls(
            host=os.environ.get("LUMIERE_QLC_HOST", "127.0.0.1"),
            port=int(os.environ.get("LUMIERE_QLC_PORT", "9999")),
        )

    def _unavailable(self) -> QlcUnavailable:
        return QlcUnavailable(
            f"QLC+ ne répond pas sur {self.host}:{self.port}. "
            "Lance QLC+ avec l'option -w (interface web activée)."
        )

    async def _command(self, cmd: str, *args: object, reply: bool = True) -> list[str]:
        """Envoie `QLC+API|cmd|args…` et renvoie les valeurs de la réponse."""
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
                        # diffusion non sollicitée : ignorée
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
        except httpx.HTTPError as exc:
            raise self._unavailable() from exc
        try:
            async with asyncio.timeout(wait):
                # /loadProject répond tout de suite ; le chargement est asynchrone.
                while not await self._is_loaded():
                    await asyncio.sleep(_POLL_INTERVAL)
        except TimeoutError:
            raise TimeoutError(
                f"QLC+ n'a pas fini de charger le projet après {wait:g} s."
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
