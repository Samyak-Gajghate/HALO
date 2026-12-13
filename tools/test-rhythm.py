"""Ubuntu 24.04 integration check. Run with dbus-run-session -- /usr/bin/python3 tools/test-rhythm.py.
Uses a private PipeWire graph, a null sink and generated PCM, never the login audio graph.
"""

import array, math, tempfile, os, time, subprocess, statistics
from pathlib import Path
from gi.repository import Gio, GLib


def run(*args):
    return subprocess.check_output(args, text=True, timeout=5).strip()


children = []


def start(*args, **kw):
    p = subprocess.Popen(args, **kw)
    children.append(p)
    return p


def wait(test, seconds=7):
    end = time.monotonic() + seconds
    while not test():
        if time.monotonic() > end:
            raise RuntimeError("Timed out waiting for " + str(test))
        GLib.MainContext.default().iteration(False)
        time.sleep(0.002)


def test(tmp):
    os.environ.update(
        HOME=str(tmp),
        HALO_OFFLINE="1",
        PIPEWIRE_RUNTIME_DIR=str(tmp),
        XDG_RUNTIME_DIR=str(tmp),
        XDG_CONFIG_HOME=str(tmp / "config"),
        XDG_STATE_HOME=str(tmp / "state"),
        XDG_CACHE_HOME=str(tmp / "cache"),
        PULSE_SERVER="unix:" + str(tmp / "pulse/native"),
        PIPEWIRE_REMOTE="pipewire-0",
        WIREPLUMBER_CONFIG_DIR=str(tmp / "wp"),
    )
    wp = tmp / "wp"
    (wp / "main.lua.d").mkdir(parents=True)
    root = Path("/usr/share/wireplumber")
    (wp / "wireplumber.conf").write_text(
        (root / "wireplumber.conf")
        .read_text()
        .replace("{ name = bluetooth.lua, type = config/lua }", "")
    )
    for sub in ["main.lua.d", "policy.lua.d"]:
        (wp / sub).mkdir(exist_ok=True)
        for f in (root / sub).glob("*.lua"):
            data = f.read_text()
            if f.name == "90-enable-all.lua":
                data = "\n".join(
                    l for l in data.splitlines() if "_monitor.enable()" not in l
                )
            (wp / sub / f.name).write_text(data)
    start("pipewire")
    wait(lambda: (tmp / "pipewire-0").exists())
    start("wireplumber")
    start("pipewire-pulse")
    wait(lambda: (tmp / "pulse/native").exists())
    time.sleep(0.6)
    run("pactl", "load-module", "module-null-sink", "sink_name=halo_test", "rate=48000")
    time.sleep(0.4)
    run("pactl", "set-default-sink", "halo_test")
    assert run("pactl", "get-default-sink") == "halo_test"
    print("Virtual output", run("pactl", "list", "short", "sinks"), flush=True)
    script = tmp / "song"
    script.write_text("play\nsleep 18000")
    start("target/debug/halo-fake-player", script)
    start("target/debug/halod")
    bus = "org.example.Halo1.Core"
    proxy = Gio.DBusProxy.new_for_bus_sync(
        Gio.BusType.SESSION,
        Gio.DBusProxyFlags.DO_NOT_AUTO_START,
        None,
        bus,
        "/org/example/Halo1/Core",
        bus,
        None,
    )
    wait(proxy.get_name_owner)
    hits = []
    tempo = []
    levels = []

    def receive(_, sender, name, args):
        if name == "Rhythm":
            attack, level, bpm = args.unpack()
            if attack:
                hits.append(time.monotonic())
            if bpm:
                tempo.append(bpm)
            levels.append(level)

    proxy.connect("g-signal", receive)

    def enable(value):
        proxy.call_sync(
            "org.freedesktop.DBus.Properties.Set",
            GLib.Variant("(ssv)", (bus, "GlowEnabled", GLib.Variant("b", value))),
            Gio.DBusCallFlags.NONE,
            2000,
            None,
        )

    samples = array.array("h", [0] * 24000)
    for _ in range(12):
        samples.extend(
            int(19000 * math.sin(math.tau * 70 * i / 48000) * math.exp(-i / 1600))
            if i < 7400
            else 0
            for i in range(24000)
        )
    samples.extend([0] * 48000)
    enable(True)
    wait(lambda: len(levels) > 4)
    player = start(
        "pacat",
        "--playback",
        "--raw",
        "--device=halo_test",
        "--format=s16le",
        "--rate=48000",
        "--channels=1",
        "--latency-msec=32",
        stdin=subprocess.PIPE,
    )
    import threading

    thread = threading.Thread(target=player.communicate, args=(samples.tobytes(),))
    started = time.monotonic()
    thread.start()
    wait(lambda: not thread.is_alive(), 12)
    assert player.returncode == 0
    enable(False)
    wait(lambda: levels[-1] == 0)
    timings = [round((x - started) * 1000) for x in hits]
    print(
        "Detected kick times (ms)",
        timings,
        "tempo",
        tempo[-1:] or "unknown",
        flush=True,
    )
    assert len(hits) == 12
    assert abs(statistics.median(tempo) - 120) <= 2
    assert max(abs((x - hits[0]) - i * 0.5) for i, x in enumerate(hits)) < 0.10
    wait(lambda: not run("pactl", "list", "short", "source-outputs"))
    print(
        "PASS: real PipeWire output monitor, FFT, attack timing, tempo, capture shutdown"
    )


with tempfile.TemporaryDirectory() as tmp:
    try:
        test(Path(tmp))
    finally:
        for p in reversed(children):
            if p.poll() is None:
                p.terminate()
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
