import importlib.util
import unittest
from pathlib import Path

try:
    import numpy as np
    spec = importlib.util.spec_from_file_location("why_voice", Path(__file__).resolve().parent.parent / "why" / "voice.py")
    wv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wv)
except ImportError:
    wv = None


@unittest.skipIf(wv is None, "needs numpy and soundfile")
class WhyVoice(unittest.TestCase):
    def test_lines_are_cut_in_the_quiet_and_get_their_pause(self):
        r = wv.RATE
        audio = np.zeros(int(4 * r))
        for a, b in ((0.2, 0.6), (0.7, 1.2), (1.6, 2.0), (2.1, 2.8)):   # two lines of two words
            audio[int(a * r):int(b * r)] = 0.5
        out, times, words, total = wv.lay_out(audio, [0.2, 0.7, 1.6, 2.1], [["a", "one two", 0.5], ["b", "three four", 1.0]])
        self.assertEqual([w[0] for w in words], ["one", "two", "three", "four"])
        self.assertGreaterEqual(times[1][1] - times[0][2], 0.49)
        self.assertAlmostEqual(len(out) / r, total, delta=0.02)
        start = words[2][1]
        self.assertLess(np.abs(out[int((start - 0.08) * r):int((start - 0.04) * r)]).max(), 0.01)
        self.assertGreater(np.abs(out[int((start + 0.05) * r):int((start + 0.1) * r)]).max(), 0.4)


if __name__ == "__main__":
    unittest.main()
