# LionChief Bluetooth controller

A small replacement for the Lionel phone app. It keeps a connection to a LionChief Bluetooth locomotive open and serves a control page you can open from any phone or browser on your network.

It needs Python 3.9+ and a computer with Bluetooth LE. It works on Linux, macOS and Windows, using [bleak](https://github.com/hbldh/bleak).

## Setup

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt    # Windows: venv\Scripts\pip
venv/bin/python server.py --scan            # optional: list nearby locos
venv/bin/python server.py                   # connects to the first loco it finds
```

Open `http://<computer-address>:8765/`. If more than one loco is in range, pass `--address` with the one you want from `--scan`. Use `--host 127.0.0.1` to keep the page off your network, and `--port` to change the port.

The loco only takes one controller at a time, so close the phone app first. The control page has no login: anyone who can reach it can drive the train.

## Protocol notes

- Service `e20a39f4-73f5-4bc4-a12f-17d1ad07a961`, write to `08590f7e-db05-467e-8757-72f6faeb13d4`, notifications on `...14d3`.
- Packet: `00 <cmd> <args...> <checksum>`, where checksum = `(256 - sum(cmd+args)) % 256`.
- No pairing is needed. The loco chirps when its connection drops, so the server keeps one open and reconnects on its own.
- **A malformed packet makes the loco drop the connection.**

| Command | Bytes | Status |
|---|---|---|
| Speed 0–31 | `45 <speed>` | confirmed |
| Direction | `46 01` forward, `46 02` reverse | confirmed |
| Bell on/off | `47 01` / `47 00` | confirmed |
| Horn on/off | `48 01` / `48 00` | confirmed |
| Lights on/off | `51 01` / `51 00` | confirmed |
| Sound volume | `4C <volume 0-7> <channel>` (**volume first**) | channel 0 = engine chug confirmed; other channels unmapped |
| Master volume | `4B ...` | rejected by our loco in every form tried |
| Horn/bell pitch | `44 01/02 0E <pitch>` | accepted, effect unverified |
| Smoke | `52 01` / `52 00` | accepted, effect unverified |
| Announcement | `4D <id> 00` | accepted, effect unverified |

The loco accepts most well-formed packets even when they do nothing, so a successful write doesn't prove a command works. Listen or watch to check.

The loco mostly sends nothing back; we once saw `00 81 02 0f 01 04 cc 0d` repeated around volume and horn commands.

Built with help from community reverse-engineering of the LionChief protocol.

## Contributing

Have a LionChief loco? Issues and pull requests are welcome, especially for the unverified commands and the unmapped sound channels in the table above. Say which loco model you tested.

Not affiliated with or endorsed by Lionel. LionChief is a trademark of Lionel LLC.

MIT licensed.
