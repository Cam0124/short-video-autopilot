import unittest

from autopilot.island import Beat, _ground


def ground(words):
    return _ground(Beat(narration=words, shot="crowd"))


class Ground(unittest.TestCase):
    def test_the_island_moves_when_the_words_say_so(self):
        self.assertEqual(ground("The blimp's winch is tipping our island!"), "tip")
        self.assertEqual(ground("Pip's shadow is sinking our whole island!"), "sink")
        self.assertEqual(ground("It filled. The island rose!"), "rise")
        self.assertEqual(ground("Subscribe to lift us 10 metres."), "rise")
        self.assertEqual(ground("We're 840 metres up. The Facebook island is at 10."), "rise")

    def test_it_stays_put_otherwise(self):
        for words in ("Rain falls on the lighthouse.", "The island never sinks.", "Pip drops the bell.", "Then a blimp arrived."):
            self.assertEqual(ground(words), "", words)


if __name__ == "__main__":
    unittest.main()
