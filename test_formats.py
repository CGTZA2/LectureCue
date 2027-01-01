"""Run with python3 -m unittest. Uses a synthetic tone, no Voicebox required."""
import io
import math
import struct
import unittest
import wave
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

import app


class Formats(unittest.TestCase):
    def test_round_trip(self):
        samples = [int(3000 * math.sin(i * 2 * math.pi * 440 / app.RATE))
                   for i in range(app.RATE)]
        source = app.wav(struct.pack("<48000h", *samples))
        with TemporaryDirectory() as folder:
            for fmt, mime in app.MIME.items():
                with self.subTest(fmt=fmt):
                    audio = app.encode(source, fmt)
                    if fmt == "wav":
                        self.assertEqual(audio, source)
                    else:
                        self.assertLess(len(audio), len(source) // 3)
                    path = Path(folder) / ("test." + fmt)
                    path.write_bytes(audio)
                    decoded = app.run(["ffmpeg", "-v", "error", "-i", str(path),
                                       "-f", "s16le", "pipe:1"], b"")
                    self.assertAlmostEqual(len(decoded)/2, app.RATE, delta=1152)

    def test_pause(self):
        with TemporaryDirectory() as folder, patch.object(app, "CACHE", Path(folder)):
            key = "a" * 32
            app.asset(key).write_bytes(app.wav(bytes(2 * app.RATE)))
            track, srt = app.mix([dict(key=key, text="Cue")] * 2, 600)
            with wave.open(io.BytesIO(track)) as stream:
                self.assertEqual(stream.getnframes(), 124800)
            self.assertIn("00:00:01,600 --> 00:00:02,600", srt)
