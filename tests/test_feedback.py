"""Visitor answers always receive a resident response before knowledge facts."""
import unittest

from knock.dialogue import answer_round
from knock.script import RING


class FeedbackTests(unittest.TestCase):
    def test_natural_unmatched_answers_get_in_character_feedback(self):
        for key in RING:
            for index in range(3):
                result = answer_round(key, index, ["我喜欢看电影"])
                self.assertEqual(result["event"], "answered")
                self.assertTrue(result["heard"])
                self.assertTrue(result["feedback"]["text"], (key, index, result))

    def test_silence_does_not_invent_an_answer(self):
        result = answer_round("gull", 0, [])
        self.assertIsNone(result["feedback"])

