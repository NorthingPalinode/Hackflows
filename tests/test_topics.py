"""Topic-pool coverage and stable per-visit selection."""
import unittest

from knock.dialogue import answer_round
from knock.encounter import Visit
from knock.script import RING, SCRIPTS, TOPIC_NUMBERS


class TopicPoolTests(unittest.TestCase):
    def test_each_resident_has_at_least_thirteen_topics(self):
        self.assertGreaterEqual(sum(len(SCRIPTS[key]["topics"]) for key in RING), 50)
        for key in RING:
            topics = SCRIPTS[key]["topics"]
            self.assertGreaterEqual(len(topics), 13)
            self.assertEqual(len({topic["id"] for topic in topics}), len(topics))
            for topic in topics:
                with self.subTest(key=key, topic=topic["id"]):
                    for field in ("id", "kind", "ask", "card", "demo", "choices"):
                        self.assertTrue(topic[field])
                    self.assertEqual(len(topic["choices"]), 2)
                    if not topic.get("legacy"):
                        self.assertEqual(len(topic["rules"]), 2)
                        self.assertEqual(len(topic["replies"]), 2)
                        self.assertTrue(topic["facts"])
                        self.assertTrue(topic["source"])
                        self.assertIn(topic["card"], SCRIPTS[key]["cards"])
                        self.assertIn("cardData", topic)

    def test_selection_is_three_unique_and_stable_for_a_visit(self):
        for key in RING:
            first = Visit("session", key="01234567-89ab-cdef-0123-456789abcdef", resident=key)
            second = Visit("session", key="01234567-89ab-cdef-0123-456789abcdef", resident=key)
            self.assertEqual(first.select_topics(), second.select_topics())
            self.assertEqual(len(first.topic_ids), 3)
            self.assertEqual(len(set(first.topic_ids)), 3)
            self.assertEqual(tuple(first.topic(i)["id"] for i in range(3)), first.topic_ids)

    def test_first_journey_keeps_original_route_and_second_journey_unlocks_random_pool(self):
        for key in RING:
            first = Visit("session", key="first", journey=1, resident=key)
            self.assertEqual(first.select_topics(), ("r1", "r2", "r3"))
            second = Visit("session", key="01234567-89ab-cdef-0123-456789abcdef",
                          journey=2, resident=key)
            selected = second.select_topics()
            self.assertEqual(len(selected), 3)
            self.assertEqual(len(set(selected)), 3)
            self.assertTrue(any(topic_id not in {"r1", "r2", "r3"} for topic_id in selected))

    def test_topic_numbers_are_a_complete_stable_shuffle(self):
        self.assertEqual(set(TOPIC_NUMBERS.values()), set(range(1, 55)))
        self.assertEqual(len(TOPIC_NUMBERS), 54)
        for key in RING:
            for topic in SCRIPTS[key]["topics"]:
                self.assertTrue(topic["topicNo"])
                self.assertTrue(SCRIPTS[key]["cards"][topic["card"]]["topicNo"])

    def test_authored_topics_answer_without_model(self):
        for key in RING:
            for topic in SCRIPTS[key]["topics"]:
                if topic.get("legacy"):
                    continue
                result = answer_round(key, 0, [topic["demo"]], demo=True, topic=topic)
                with self.subTest(key=key, topic=topic["id"]):
                    self.assertEqual(result["event"], "answered")
                    self.assertTrue(result["reply"]["text"])
                    self.assertTrue(result["facts"])
                    self.assertIn(result["card"], SCRIPTS[key]["cards"])
                    self.assertEqual(result["cardData"]["source"], topic["source"])


if __name__ == "__main__":
    unittest.main()
