"""Run the directory and fleet controls together with one laptop command."""

import asyncio
import os

import uvicorn

import fleet
import main


async def serve():
    if not fleet.DATA.exists():
        fleet.init("tb3.local")
    # Validate existing state before starting either listener. Never replace keys.
    for filename in ("tls.crt", "tls.key", "release.pub", "operator.password", "fleet.sqlite", "host"):
        if not (fleet.DATA / filename).is_file():
            raise RuntimeError(f"Incomplete fleet setup: missing {fleet.DATA / filename}")
    host = (fleet.DATA / "host").read_text().strip()
    print(f"Fleet controls: https://{host}:8443/", flush=True)
    print(f"Login: fleet; password file: {fleet.DATA / 'operator.password'}", flush=True)
    servers = [
        uvicorn.Server(uvicorn.Config(main.app, host="0.0.0.0", port=main.PORT,
                                      proxy_headers=False, ws="none")),
        uvicorn.Server(uvicorn.Config(fleet.app, host="0.0.0.0", port=8443,
                                      ssl_certfile=str(fleet.DATA / "tls.crt"),
                                      ssl_keyfile=str(fleet.DATA / "tls.key"),
                                      proxy_headers=False, ws="none")),
    ]
    tasks = [asyncio.create_task(server.serve()) for server in servers]
    try:
        # A failed listener must not leave the other dashboard running alone.
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for server in servers:
            server.should_exit = True
        await asyncio.gather(*tasks)


def run():
    os.umask(0o077)
    asyncio.run(serve())


if __name__ == "__main__":
    run()
