"""C-069 TurtleBot directory. Start with `python main.py` on the lab Wi-Fi."""

import os
import socket
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from ipaddress import IPv4Address, ip_address
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import AliasChoices, BaseModel, Field, IPvAnyAddress, field_validator
from zeroconf import IPVersion, ServiceInfo
from zeroconf.asyncio import AsyncZeroconf

BASE_DIR = Path(__file__).resolve().parent
PORT = 8000
OFFLINE_AFTER = 20  # Robot heartbeats arrive every 10 seconds.
robots = {}  # Keyed by unique robot name; repopulated by heartbeats after restart.
templates = Jinja2Templates(directory=BASE_DIR / "templates")


class RobotData(BaseModel):
    """The IP is optional: normally we use the robot's connection address."""

    name: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    heartbeat_interval: int | None = Field(default=None, gt=0)
    ip: IPvAnyAddress | None = None
    ros_domain_id: int = Field(default=0, validation_alias=AliasChoices("ros_domain_id", "ROS_DOMAIN_ID"))

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


def get_local_ip():
    """Find the LAN IPv4 address without sending a packet; allow a Wi-Fi override."""
    address = os.getenv("TB3_ADVERTISE_IP")
    if not address:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("224.0.0.251", 5353))
            address = sock.getsockname()[0]
    parsed = IPv4Address(address)
    if parsed.is_loopback or parsed.is_unspecified or parsed.is_multicast:
        raise RuntimeError("Connect to Wi-Fi or set TB3_ADVERTISE_IP to your Wi-Fi IPv4 address.")
    return str(parsed)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Advertise tb3.local while the app runs, and clean up when it stops."""
    ip = get_local_ip()
    info = ServiceInfo(
        "_http._tcp.local.",
        "C-069 TurtleBots._http._tcp.local.",
        addresses=[socket.inet_aton(ip)],
        port=PORT,
        properties={"path": "/"},
        server="tb3.local.",
    )
    zc = AsyncZeroconf(interfaces=[ip], ip_version=IPVersion.V4Only)
    registered = False
    try:
        broadcast = await zc.async_register_service(info)
        registered = True
        await broadcast
        print(f"Dashboard: http://tb3.local:{PORT} (LAN IP: {ip})")
        yield
    finally:
        try:
            if registered:
                await zc.async_unregister_service(info)
        finally:
            await zc.async_close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/fleet-certificate")
def fleet_certificate():
    """Public certificate; the installer's pairing code pins its SHA-256 digest."""
    data = Path(os.environ.get("TB3_FLEET_DATA", BASE_DIR / "data/fleet"))
    certificate = data / "tls.crt"
    if not certificate.is_file():
        raise HTTPException(503, "Fleet controls have not been initialized")
    return FileResponse(certificate, media_type="application/x-pem-file")


@app.post("/robot_data")
async def register_robot(payload: RobotData, request: Request):
    """Add a robot or refresh its IP and last-seen time using the same name."""
    address = str(payload.ip) if payload.ip else (request.client.host if request.client else "")
    try:
        address = str(ip_address(address))
    except ValueError:
        raise HTTPException(400, "Could not determine robot IP; supply a valid ip field.")
    seen = datetime.now(timezone.utc)
    robots[payload.name] = {
        "name": payload.name,
        "ip": address,
        "ros_domain_id": payload.ros_domain_id,
        "heartbeat": time.monotonic(),
        "offline_after": max(OFFLINE_AFTER, 2 * (payload.heartbeat_interval or 0)),
        "last_seen_iso": seen.isoformat(),
        "last_seen_label": seen.strftime("%d %b, %H:%M UTC"),
    }
    return {"status": "success", "name": payload.name, "ip": address}


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, fragment: str | None = None):
    """Serve the page, or just its robot cards for the five-second HTML refresh."""
    now = time.monotonic()
    entries = [dict(robot, online=now - robot["heartbeat"] < robot["offline_after"]) for robot in robots.values()]
    entries.sort(key=lambda robot: (not robot["online"], robot["name"]))
    online = sum(robot["online"] for robot in entries)
    host_file = Path(os.environ.get("TB3_FLEET_DATA", BASE_DIR / "data/fleet")) / "host"
    fleet_host = host_file.read_text().strip() if host_file.is_file() else None
    return templates.TemplateResponse(
        request=request,
        name="robots.html" if fragment == "robots" else "index.html",
        context={"robots": entries, "online": online, "offline": len(entries) - online,
                 "fleet_host": fleet_host},
        headers={"Cache-Control": "no-store"},
    )


if __name__ == "__main__":
    from server import run

    run()
