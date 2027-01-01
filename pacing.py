"""Segment English narration at punctuation and pad natural silences."""
from array import array
import re
import sys

# Minimum gaps in milliseconds for sentences, clauses and commas.
PRESETS = {"lecture": (650, 420, 260), "deliberate": (900, 600, 380)}
BREAK = re.compile(r"""([.!?…]+|[,;:]|[—–])["'”’)}\]]*(?=\s)""")
ABBR = re.compile(r"(?:\b(?:mr|mrs|ms|dr|prof|sr|jr|st|fig|eq|vol|no|vs|e\.g|i\.e|et al)|\b(?-i:[A-Z])|(?:\b[A-Za-z]\.)+[A-Za-z])\.$", re.I)


def phrases(text):
    """Return (spoken text, break category) pairs. No pause after the last phrase."""
    start = 0
    for m in BREAK.finditer(text):
        before = text[start:m.end()].strip()
        after = text[m.end():].strip()
        if not before or not after:
            continue
        mark = m[1]
        if mark == "." and ABBR.search(text[:m.end(1)]):
            continue
        kind = 2 if mark == "," else 1 if mark in ";:—–" else 0
        # Keep short introductory phrases and small list items in context.
        if kind and (len(before.split()) < 3 or len(after.split()) < 3):
            continue
        if not any(ch.isalnum() for ch in before) or not any(ch.isalnum() for ch in after):
            continue
        yield before, kind
        start = m.end()
    yield text[start:].strip(), None


def quiet_edge(pcm, rate, reverse=False):
    """Count contiguous low-level 5 ms frames at one end of mono PCM."""
    step = rate // 200
    samples = array("h", pcm[-rate*2:] if reverse else pcm[:rate*2])
    if sys.byteorder != "little":
        samples.byteswap()
    if reverse:
        samples.reverse()
    count = 0
    for i in range(0, len(samples) - step + 1, step):
        if max(map(abs, samples[i:i+step])) > 100:
            break
        count += step
    return count


def assemble(parts, preset, rate):
    gaps = PRESETS[preset]
    out = bytearray()
    previous = None
    for pcm, kind in parts:
        if previous is not None:
            target = round(rate * gaps[previous] / 1000)
            extra = max(0, target - trailing - quiet_edge(pcm, rate))
            out.extend(bytes(2 * extra))
        out.extend(pcm)
        previous = kind
        if kind is not None:
            trailing = quiet_edge(pcm, rate, True)
    return bytes(out)
