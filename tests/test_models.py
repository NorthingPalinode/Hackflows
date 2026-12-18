"""Optional offline smoke tests. All sound is synthesized, all pixels are generated here."""
import unittest

from knock.desktop import DesktopSensors, KeywordRecognizer, SPEECH, HANDS, match_words
from knock.story import RESIDENTS

try:
    import mediapipe as mp
    import numpy as np
    from tools.voices import engine, synth, MODEL
except ImportError:
    MODEL=None


class KeywordTests(unittest.TestCase):
    def test_silence_and_ambiguity(self):
        for person in RESIDENTS:
            words=[r.label for r in person.routes[:2]]
            self.assertIsNone(match_words("",words))
            self.assertIsNone(match_words("天气真好",words))
            self.assertIsNone(match_words("还是".join(words),words))
            self.assertEqual(match_words("我 选 "+words[1],words),1)


@unittest.skipUnless(MODEL and MODEL.exists() and SPEECH.exists() and HANDS.exists(),
                     "Optional perception or authoring models missing")
class LocalModels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sensors=DesktopSensors()
        cls.sensors.prepare()
        cls.tts=engine(deterministic=True)

    @classmethod
    def tearDownClass(cls):
        cls.sensors.close()

    def test_blank_synthetic_image_has_no_hands(self):
        image=mp.Image(image_format=mp.ImageFormat.SRGB,data=np.zeros((480,640,3),np.uint8))
        result=self.sensors.detector.detect_for_video(image,1)
        self.assertEqual(len(result.hand_landmarks),0)

    def test_synthetic_keywords(self):
        for r in RESIDENTS:
            labels=[route.label for route in r.routes[:2]]
            for index,word in enumerate(labels):
                with self.subTest(label=word):
                    rec=KeywordRecognizer(self.sensors.speech,labels)
                    samples,rate=synth(self.tts,word,(2,1,1))
                    self.assertEqual(rate,16000)
                    data=bytes(6400)+(samples*32767).astype("<i2").tobytes()+bytes(41600)
                    event=None
                    for start in range(0,len(data),3200):
                        event=rec.feed(data[start:start+3200])
                        if event:break
                    self.assertEqual(event,("first","second")[index])


if __name__=="__main__":
    unittest.main()
