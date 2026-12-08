"""Publish WAV and PCM from a reusable mono audio master."""
import argparse
import hashlib
import io
import json
import shutil
import struct
import sys
import wave
from pathlib import Path
from tempfile import NamedTemporaryFile


def write_wav(path, rate, samples):
    """Write a little-endian 16-bit mono master or derivative."""
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        stream.writeframes(samples)


def prepare(folder, source, threshold):
    """Build a master only when source content or profile changed."""
    content = source.read_bytes()
    identity = hashlib.sha256(f"trim:{threshold}:".encode() + content).hexdigest()
    directory = folder / "masters"
    directory.mkdir(exist_ok=True, parents=True)
    master = directory / (identity + ".wav")
    if master.is_file():
        return master, 0
    with wave.open(io.BytesIO(content), "rb") as stream:
        if stream.getnchannels() != 1 or stream.getsampwidth() != 2:
            raise ValueError("input must be a mono 16-bit WAV")
        pcm = stream.readframes(stream.getnframes())
        rate = stream.getframerate()
    first, end = None, 0
    for index, (sample,) in enumerate(struct.iter_unpack("<h", pcm)):
        if abs(sample) > threshold:
            if first is None:
                first = 2 * index
            end = 2 * (index + 1)
    cleaned = pcm[first:end] if first is not None else b""
    stage = None
    try:
        with NamedTemporaryFile(dir=directory, delete=False) as staged:
            stage = Path(staged.name)
        write_wav(stage, rate, cleaned)
        stage.replace(master)
    finally:
        if stage is not None:
            stage.unlink(missing_ok=True)
    return master, 1


def main():
    """Prepare a master or publish WAV and raw PCM derivatives."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "publish"))
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--threshold", type=int, default=10)
    args = parser.parse_args()
    if not 0 <= args.threshold <= 32768:
        parser.error("threshold must be within 0..32768")
    try:
        master, cleanings = prepare(args.folder, args.source, args.threshold)
        outputs = {}
        if args.action == "publish":
            shutil.copyfile(master, args.folder / "result.wav")
            with wave.open(str(master), "rb") as stream:
                (args.folder / "result.pcm").write_bytes(stream.readframes(stream.getnframes()))
            outputs = {"result.wav": master.stem, "result.pcm": master.stem}
        print(json.dumps({"cleanings": cleanings, "master": master.stem, "outputs": outputs}))
    except (OSError, EOFError, ValueError, wave.Error) as error:
        print(error, file=sys.stderr)
        return 2
    return 0
