import asyncio

import pytest

from lumiere.qlc.bridge import FunctionInfo, QlcBridge, QlcUnavailable, parse_functions


async def test_ping(fake_qlc):
    assert await QlcBridge(port=fake_qlc.port).ping() is True


async def test_ping_unavailable():
    assert await QlcBridge(port=1).ping() is False


async def test_load_project(fake_qlc):
    b = QlcBridge(port=fake_qlc.port)
    await b.load_project(b"<Workspace/>")
    assert fake_qlc.last_project == b"<Workspace/>"
    assert fake_qlc.project_loaded


async def test_load_project_timeout(fake_qlc):
    fake_qlc.load_delay = 5
    b = QlcBridge(port=fake_qlc.port)
    with pytest.raises(TimeoutError, match="QLC"):
        await b.load_project(b"<Workspace/>", wait=0.6)


async def test_functions_roundtrip(fake_qlc):
    fake_qlc.functions = {3: "AI/Demo/Show", 7: "Red|Blue"}
    b = QlcBridge(port=fake_qlc.port)
    assert await b.list_functions() == [
        FunctionInfo(3, "AI/Demo/Show"),
        FunctionInfo(7, "Red|Blue"),
    ]
    await b.set_function_running(3, True)
    assert await b.get_function_status(3) == "Running"
    await b.set_function_running(3, False)
    assert await b.get_function_status(3) == "Stopped"


async def test_empty_functions(fake_qlc):
    assert await QlcBridge(port=fake_qlc.port).list_functions() == []


def test_parse_functions_edge_cases():
    assert parse_functions([]) == []
    assert parse_functions([""]) == []
    assert parse_functions(["1", "A", "2", "B"]) == [FunctionInfo(1, "A"), FunctionInfo(2, "B")]
    assert parse_functions(["1", "A", "b", "2", "C"]) == [FunctionInfo(1, "A|b"), FunctionInfo(2, "C")]
    assert parse_functions(["1", "2024"]) == [FunctionInfo(1, "2024")]
    assert parse_functions(["1", "A", "2"]) == [FunctionInfo(1, "A|2")]


async def test_unavailable():
    with pytest.raises(QlcUnavailable, match="-w"):
        await QlcBridge(port=1).list_functions()


async def test_unavailable_exact_message():
    with pytest.raises(QlcUnavailable) as e:
        await QlcBridge(port=1).list_functions()
    assert str(e.value) == (
        "QLC+ is not answering on 127.0.0.1:1. Start QLC+ with the -w option (web access enabled)."
    )


async def test_unavailable_load_project():
    with pytest.raises(QlcUnavailable, match="-w"):
        await QlcBridge(port=1).load_project(b"<Workspace/>")


async def test_http_without_websocket_is_unavailable(fake_qlc):
    # Serveur HTTP qui répond 404 sur /qlcplusWS (QLC+ lancé sans -w, autre service)
    async def handle(reader, writer):
        await reader.read(1024)
        writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        with pytest.raises(QlcUnavailable, match="-w"):
            await QlcBridge(port=port).list_functions()
    finally:
        server.close()
        await server.wait_closed()


def test_from_env(monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_HOST", "10.0.0.5")
    monkeypatch.setenv("LUMIERE_QLC_PORT", "1234")
    b = QlcBridge.from_env()
    assert (b.host, b.port) == ("10.0.0.5", 1234)


async def test_stop_all_stops_running_functions(fake_qlc):
    fake_qlc.functions = {1: "A", 2: "B", 3: "C"}
    fake_qlc.status = {1: "Running", 3: "Running"}
    assert await QlcBridge(port=fake_qlc.port).stop_all() == 2
    assert set(fake_qlc.status.values()) == {"Stopped"}
    assert await QlcBridge(port=fake_qlc.port).stop_all() == 0


async def test_stop_all_gives_up_after_the_timeout(fake_qlc):
    fake_qlc.functions = {1: "A"}
    fake_qlc.status = {1: "Running"}
    fake_qlc.sticky = {1}
    assert await QlcBridge(port=fake_qlc.port).stop_all(wait=0.5) == 1


@pytest.mark.parametrize("status", [400, 500])
async def test_load_project_http_error_is_not_the_w_message(fake_qlc, status):
    fake_qlc.load_status = status
    with pytest.raises(QlcUnavailable, match=rf"refused the project \(HTTP {status}\)") as info:
        await QlcBridge(port=fake_qlc.port).load_project(b"<Workspace/>")
    assert "-w option" not in str(info.value)


@pytest.mark.parametrize("value", ["abc", "0", "70000", ""])
def test_invalid_port_env_is_an_english_error(monkeypatch, value):
    monkeypatch.setenv("LUMIERE_QLC_PORT", value)
    if value == "":
        assert QlcBridge.from_env().port == 9999
        return
    with pytest.raises(QlcUnavailable, match="LUMIERE_QLC_PORT must be a port number"):
        QlcBridge.from_env()
