"""Check that one command runs and stops both dashboards without replacing trust."""

import asyncio
import base64
from contextlib import asynccontextmanager
import ssl
from urllib.request import build_opener, HTTPSHandler, ProxyHandler, Request

import server


def test_combined_server(tmp_path, monkeypatch):
    data = tmp_path / "fleet"
    monkeypatch.setattr(server.fleet, "DATA", data)
    monkeypatch.setenv("TB3_FLEET_DATA", str(data))
    config = server.uvicorn.Config
    server_class = server.uvicorn.Server
    running = []

    @asynccontextmanager
    async def no_mdns(app):
        yield

    monkeypatch.setattr(server.main.app.router, "lifespan_context", no_mdns)

    def test_config(app, **kwargs):
        kwargs.update(host="127.0.0.1", port=0, log_level="error")
        return config(app, **kwargs)

    def test_server(cfg):
        instance = server_class(cfg)
        running.append(instance)
        return instance

    monkeypatch.setattr(server.uvicorn, "Config", test_config)
    monkeypatch.setattr(server.uvicorn, "Server", test_server)

    async def exercise():
        task = asyncio.create_task(server.serve())
        try:
            for _ in range(500):
                if len(running) == 2 and all(instance.started for instance in running):
                    break
                await asyncio.sleep(0.01)
            assert len(running) == 2 and all(instance.started for instance in running)
            assert all(instance.servers[0].sockets for instance in running)
            http_port = running[0].servers[0].sockets[0].getsockname()[1]
            https_port = running[1].servers[0].sockets[0].getsockname()[1]

            def check_pages():
                client = build_opener(ProxyHandler({}), HTTPSHandler(
                    context=ssl.create_default_context(cafile=str(data / "tls.crt"))))
                with client.open(f"http://127.0.0.1:{http_port}/", timeout=5) as response:
                    assert b"Fleet controls" in response.read()
                with client.open(f"http://127.0.0.1:{http_port}/fleet-certificate", timeout=5) as response:
                    assert response.read() == (data / "tls.crt").read_bytes()
                password = (data / "operator.password").read_text()
                authorization = base64.b64encode(("fleet:" + password).encode()).decode()
                request = Request(f"https://127.0.0.1:{https_port}/",
                                  headers={"Authorization": "Basic " + authorization})
                with client.open(request, timeout=5) as response:
                    assert b"Add a robot" in response.read()

            await asyncio.to_thread(check_pages)
        finally:
            # Ending one listener must also stop its companion.
            if running:
                running[-1].should_exit = True
            await asyncio.wait_for(task, timeout=10)
        assert all(not listener.is_serving() for instance in running for listener in instance.servers)

    asyncio.run(exercise())
    certificate = (data / "tls.crt").read_bytes()
    credential = (data / "operator.password").read_bytes()
    running.clear()
    asyncio.run(exercise())
    assert (data / "tls.crt").read_bytes() == certificate
    assert (data / "operator.password").read_bytes() == credential
