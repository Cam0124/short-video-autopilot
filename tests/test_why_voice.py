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
    def test_the_reading_is_left_alone(self):
        r = wv.RATE
        audio = np.random.default_rng(1).normal(0, 0.1, 3 * r)
        said = [(0.2, 0.6), (0.7, 1.2), (1.6, 2.0), (2.1, 2.8)]
        out, times, words, total = wv.lay_out(audio, said, [["a", "one two", 0.5], ["b", "three four", 1.0]])
        a = int(wv.LEAD * r)
        self.assertTrue(np.array_equal(out[a:a + int(2.8 * r)], audio[:int(2.8 * r)]))   # nothing is cut or padded between lines
        self.assertEqual([w[0] for w in words], ["one", "two", "three", "four"])
        self.assertAlmostEqual(words[2][1], 1.6 + wv.LEAD, delta=0.001)
        self.assertAlmostEqual(total, 2.8 + wv.LEAD + 1.0, delta=0.01)
        self.assertAlmostEqual(len(out) / r, total, delta=0.01)


if __name__ == "__main__":
    unittest.main()
