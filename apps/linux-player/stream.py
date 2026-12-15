"""Resolve an indexed M4A once. Read segment numbers on stdin, return framed PCM."""
import json
import signal
import subprocess
import sys
import time
from struct import unpack_from

import yt_dlp
from yt_dlp.networking import Request


def read_range(client, track, start, end):
    size = track["filesize"]
    for attempt in range(3):
        try:
            headers = dict(track["http_headers"])
            headers.update({"Accept-Encoding": "identity", "Range": f"bytes={start}-{end-1}"})
            with client.urlopen(Request(track["url"], headers=headers)) as response:
                expected = f"bytes {start}-{end-1}/{size}"
                if response.status != 206 or response.headers.get("Content-Range") != expected:
                    raise ValueError("range mismatch")
                data = response.read(end-start+1)
                if len(data) != end-start:
                    raise ValueError("truncated segment")
                return data
        except Exception as error:
            if attempt == 2 or getattr(error, "status", None) in (403, 404, 416):
                raise
            time.sleep(0.35 * (2**attempt))


def index(data, size):
    pos = 0
    while data[pos+4:pos+8] != b"sidx":
        length = unpack_from(">I", data, pos)[0]
        if length < 8:
            raise ValueError("bad box")
        pos += length
    end = pos + unpack_from(">I", data, pos)[0]
    version = data[pos+8]
    rate = unpack_from(">I", data, pos+16)[0]
    if version not in (0, 1) or rate not in (44100, 48000) or end > len(data):
        raise ValueError("unsupported audio index")
    cursor = pos + (36 if version else 28)
    offset = end + unpack_from(">Q" if version else ">I", data, cursor-(8 if version else 4))[0]
    count = unpack_from(">H", data, cursor+2)[0]
    if not count or cursor+4+12*count > end:
        raise ValueError("invalid index")
    parts = []
    for i in range(count):
        length, frames = unpack_from(">II", data, cursor+4+12*i)
        if not (0 < length <= 2**21 and 0 < frames <= rate*20 and offset+length <= size):
            raise ValueError("invalid segment")
        parts.append((offset, offset+length, frames))
        offset += length
    return data[:pos], rate, parts


def serve(client, url):
    track = client.extract_info(url, download=False)
    size = track.get("filesize")
    if not size or size > 96*1024*1024 or track.get("is_live") or track.get("has_drm"):
        raise ValueError("unsupported track")
    time.sleep(max(0, (track.get("available_at") or 0) - time.time()))
    prefix = read_range(client, track, 0, min(size, 16384))
    init, rate, parts = index(prefix, size)
    fields = "id title track artist uploader channel thumbnail duration album filesize".split()
    metadata = {k: track.get(k) for k in fields}
    metadata.update(rate=rate, frames=[p[2] for p in parts])
    print(json.dumps(metadata), flush=True)
    recent = {}
    for line in sys.stdin:
        i = int(line)
        start, end, frames = parts[i]
        if start < len(prefix):
            fragment = prefix[start:end]
            if end > len(prefix):
                fragment += read_range(client, track, len(prefix), end)
        else:
            fragment = read_range(client, track, start, end)
        # Supply AAC overlap at sequential joins, then discard that preroll.
        warm = recent.get(i-1, b"")
        # The edit list trims encoder delay only at the beginning of the file.
        first = i-1 if warm else i
        decoded = subprocess.run(
            ["ffmpeg", "-v", "error", "-xerror", "-f", "mov", "-ignore_editlist", str(int(first != 0)), "-i", "pipe:0",
             "-map", "0:a:0", "-ac", "2", "-ar", str(rate), "-f", "s16le", "pipe:1"],
            input=init+warm+fragment, stdout=subprocess.PIPE, timeout=5, check=True).stdout
        skip = parts[first][2]*4 if warm else 0
        pcm = decoded[skip:skip+frames*4]
        if len(pcm) != frames*4:
            raise ValueError("short decoded audio")
        recent[i] = fragment
        if len(recent) > 4:
            del recent[next(iter(recent))]
        sys.stdout.buffer.write(pcm)
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    with yt_dlp.YoutubeDL(dict(format="bestaudio[ext=m4a][protocol=https]", noplaylist=True,
                              quiet=True, no_warnings=True, noprogress=True, cachedir=False,
                              socket_timeout=5, retries=1, extractor_retries=1)) as client:
        serve(client, sys.argv[1])
