import json
import os
import unittest
from unittest.mock import Mock, patch

from knock.minimax import MiniMaxTTS


class Response:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return json.dumps(self.payload).encode("utf-8")


class MiniMaxTests(unittest.TestCase):
    def test_missing_key_is_a_local_noop(self):
        with patch.dict(os.environ, {}, clear=True), patch("knock.settings.project_env", return_value=""):
            opener = Mock()
            self.assertIsNone(MiniMaxTTS(opener=opener).synthesize("你好", "gull"))
            opener.assert_not_called()

    def test_success_decodes_hex_and_sends_voice_settings(self):
        opener = Mock(return_value=Response({
            "data": {"audio": "494433"},
            "base_resp": {"status_code": 0, "status_msg": "success"},
        }))
        with patch.dict(os.environ, {"MINIMAX_API_KEY": "test-key"}, clear=True), \
                patch("knock.settings.project_env", return_value=""):
            engine = MiniMaxTTS(opener=opener)
            self.assertEqual(engine.synthesize("欢迎来到青岛。", "gull"), b"ID3")
        request = opener.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        self.assertEqual(request.full_url, "https://api-bj.minimaxi.com/v1/t2a_v2")
        body = json.loads(request.data)
        self.assertEqual(body["model"], "speech-2.8-turbo")
        self.assertEqual(body["voice_setting"]["voice_id"], "Chinese (Mandarin)_Cute_Spirit")
        self.assertFalse(body["stream"])

    def test_api_error_is_not_returned_as_audio(self):
        opener = Mock(return_value=Response({
            "data": {"audio": "00"},
            "base_resp": {"status_code": 1004, "status_msg": "auth failed"},
        }))
        with patch.dict(os.environ, {"MINIMAX_API_KEY": "test-key"}, clear=True), \
                patch("knock.settings.project_env", return_value=""):
            self.assertIsNone(MiniMaxTTS(opener=opener).synthesize("你好", "gull"))


if __name__ == "__main__":
    unittest.main()
