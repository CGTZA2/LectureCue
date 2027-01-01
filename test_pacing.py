import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import app
from pacing import assemble, phrases


class Pacing(unittest.TestCase):
    def test_boundaries(self):
        line = 'Dr. Jones used 3.5 units. “Did it work?” Yes!'
        self.assertEqual(list(phrases(line)), [
            ('Dr. Jones used 3.5 units.', 0), ('“Did it work?”', 0), ('Yes!', None)])
        self.assertEqual(list(phrases('One, two, three.')), [('One, two, three.', None)])
        self.assertEqual(list(phrases('Before we begin, look at this: the line rises.')), [
            ('Before we begin,', 2), ('look at this:', 1), ('the line rises.', None)])

    def test_existing_silence_counts(self):
        tone = b'\xff\x12' * 100
        audio = assemble([(tone + bytes(400), 0), (bytes(200) + tone, None)], "lecture", 1000)
        self.assertEqual(audio, tone + bytes(1300) + tone)
        self.assertEqual(assemble([(tone + bytes(1600), 0), (tone, None)], "lecture", 1000),
                         tone + bytes(1600) + tone)

    def test_cached_phrases_and_switching(self):
        with TemporaryDirectory() as tmp, patch.object(app, 'CACHE', Path(tmp)), \
                patch.object(app, 'synthesize', return_value=b'\xff\x12' * 4800) as synth:
            text = 'Start here. Next step.'
            first = app.render(text)
            second = app.render(text, pace='deliberate')
            self.assertEqual(synth.call_count, 2)
            self.assertEqual(app.asset(second).stat().st_size - app.asset(first).stat().st_size, 24000)
            self.assertEqual(first, app.render(text))
            self.assertNotEqual(first, app.render(text, pace='original'))
            self.assertEqual(synth.call_count, 3)
