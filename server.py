"""LionChief Bluetooth controller: keeps a connection to the loco open and serves a control page.

    python server.py                  connect to the first LionChief loco found
    python server.py --address ADDR   connect to a specific loco
    python server.py --scan           list nearby LionChief locos and exit
"""
import argparse, asyncio, signal, time, pathlib
from aiohttp import web
from bleak import BleakClient, BleakScanner

NAME_PREFIX = "LC-"  # LionChief locos advertise as LC-0-1-XXXX-XXXX
WR = "08590f7e-db05-467e-8757-72f6faeb13d4"
NT = "08590f7e-db05-467e-8757-72f6faeb14d3"
HERE = pathlib.Path(__file__).parent

state = {"connected": False, "speed": 0, "dir": "fwd", "lights": True}
notifications = []  # (timestamp, hex) of anything the train sends back
client = None


def pkt(*v):
    return bytes([0, *v, (256 - sum(v)) % 256])


async def send(*v):
    if not (client and client.is_connected):
        raise web.HTTPServiceUnavailable(text="train not connected")
    await client.write_gatt_char(WR, pkt(*v), response=True)


def on_notify(_h, data):
    notifications.append((time.time(), data.hex()))
    del notifications[:-200]
    print("notify:", data.hex(), flush=True)


async def find_loco(address=None, timeout=15):
    if address:
        return await BleakScanner.find_device_by_address(address, timeout=timeout)
    return await BleakScanner.find_device_by_filter(
        lambda d, _ad: (d.name or "").startswith(NAME_PREFIX), timeout=timeout)


async def scan():
    found = await BleakScanner.discover(timeout=10)
    locos = [d for d in found if (d.name or "").startswith(NAME_PREFIX)]
    for d in locos:
        print(d.address, d.name)
    if not locos:
        print("No LionChief locos found. Is the loco powered on and not connected to a phone?")


async def ble_loop():
    global client
    while True:
        try:
            dev = await find_loco(args.address)
            if not dev:
                continue
            client = BleakClient(dev, timeout=20)
            await client.connect()
            await client.start_notify(NT, on_notify)
            state["connected"] = True
            print("connected", flush=True)
            while client.is_connected:
                await asyncio.sleep(1)
        except Exception as e:
            print("ble error:", e, flush=True)
        state["connected"] = False
        await asyncio.sleep(2)


# name -> function(value) returning command bytes
def b(x): return 1 if x else 0
def sp(x): return (int(x) + 256) % 256  # signed pitch -2..2

COMMANDS = {
    "horn":        lambda v: (0x48, b(v)),
    "bell":        lambda v: (0x47, b(v)),
    "lights":      lambda v: (0x51, b(v)),
    "speed":       lambda v: (0x45, max(0, min(31, int(v)))),
    "direction":   lambda v: (0x46, 1 if v == "fwd" else 2),
    "smoke":       lambda v: (0x52, b(v)),
    "announce":    lambda v: (0x4D, int(v), 0),
    # 0x4C is <volume> then <channel> (confirmed: 4C 00 00 muted the engine chug).
    # Channel 0 = engine (confirmed); 1-3 are guesses for horn/bell/speech.
    "engine_vol":  lambda v: (0x4C, int(v), 0),
    "horn_vol":    lambda v: (0x4C, int(v), 1),
    "bell_vol":    lambda v: (0x4C, int(v), 2),
    "speech_vol":  lambda v: (0x4C, int(v), 3),
    "horn_pitch":  lambda v: (0x44, 1, 0x0E, sp(v)),
    "bell_pitch":  lambda v: (0x44, 2, 0x0E, sp(v)),
}


async def api_cmd(req):
    body = await req.json()
    name, val = body["cmd"], body.get("value")
    print("cmd", name, val, flush=True)
    if name == "master_vol":  # 0x4B is rejected by this loco; set every channel instead
        for ch in (0, 1, 2, 3, 4):
            await send(0x4C, int(val), ch)
        return web.json_response({"ok": True, **state})
    if name == "raw":  # list of ints, checksum added automatically
        await send(*[int(x) for x in val])
    else:
        await send(*COMMANDS[name](val))
    if name == "speed": state["speed"] = int(val)
    if name == "direction": state["dir"] = val
    if name == "lights": state["lights"] = bool(val)
    return web.json_response({"ok": True, **state})


async def api_state(_req):
    return web.json_response({**state, "notifications": notifications[-20:]})


async def index(_req):
    return web.FileResponse(HERE / "index.html")


async def main():
    if args.scan:
        return await scan()
    app = web.Application()
    app.add_routes([web.get("/", index), web.get("/state", api_state), web.post("/cmd", api_cmd)])
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, args.host, args.port).start()
    print(f"control page: http://{args.host}:{args.port}/", flush=True)

    # Disconnect cleanly on Ctrl-C or kill. Otherwise the OS can keep the loco
    # connected after we exit, it stops advertising, and the next run can't find it.
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows: Ctrl-C still raises KeyboardInterrupt
            pass
    ble = asyncio.create_task(ble_loop())
    try:
        await stop.wait()
    finally:
        ble.cancel()
        if client and client.is_connected:
            await client.disconnect()
            print("disconnected from loco", flush=True)
        await runner.cleanup()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="LionChief Bluetooth controller")
    ap.add_argument("--address", help="loco Bluetooth address (default: first LionChief found)")
    ap.add_argument("--host", default="0.0.0.0", help="web server address (default: all interfaces)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--scan", action="store_true", help="list nearby locos and exit")
    args = ap.parse_args()
    asyncio.run(main())
