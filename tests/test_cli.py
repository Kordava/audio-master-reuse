"""Verify audio-master-reuse through its installed CLI."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
import struct
import wave


def command(*args, expected=0, input=None, cwd=None):
    """Run the installed command and require the expected exit status."""
    result = subprocess.run(["audio-master-reuse", *args], input=input, text=True, cwd=cwd,
                            capture_output=True, timeout=12)
    if result.returncode != expected:
        raise AssertionError(f"status {result.returncode}: {result.stderr}")
    return result


class CommandTests(unittest.TestCase):
    """Exercise the external command and its resulting state."""


    def test_reuse_and_profile_change(self):
        """Read both derivatives and verify their provenance and cleaning count."""
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            source = folder / "source.wav"
            with wave.open(str(source), "wb") as stream:
                stream.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                stream.writeframes(struct.pack("<5h", 0, 20, 200, -50, 0))
            initial = json.loads(command("prepare", source, folder).stdout)
            self.assertEqual(initial["cleanings"], 1)
            for threshold, samples, count in ((10, (20, 200, -50), 0), (80, (200,), 1), (80, (200,), 0)):
                published = json.loads(command("publish", source, folder, "--threshold", str(threshold)).stdout)
                self.assertEqual(published["cleanings"], count)
                self.assertEqual(published["master"] == initial["master"], threshold == 10)
                self.assertEqual(set(published["outputs"].values()), {published["master"]})
                self.assertEqual(set(published["outputs"]), {"result.wav", "result.pcm"})
                expected = struct.pack("<" + "h"*len(samples), *samples)
                self.assertEqual((folder / "result.pcm").read_bytes(), expected)
                with wave.open(str(folder / "result.wav"), "rb") as stream:
                    self.assertEqual(stream.getframerate(), 8000)
                    self.assertEqual(stream.readframes(stream.getnframes()), expected)


if __name__ == "__main__":
    unittest.main()
