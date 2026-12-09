import json
import unittest

from core.brain import Brain


class BrainActionTests(unittest.TestCase):
    def test_code_requests_receive_a_larger_response_budget(self):
        response_body = {
            "message": {
                "content": json.dumps(
                    {
                        "emotion": "focused",
                        "reply": "Готовый пример.",
                        "action": None,
                    }
                )
            }
        }
        from unittest.mock import patch

        with patch.object(
            Brain,
            "_ollama_request",
            return_value=response_body,
        ) as ollama_request:
            Brain._ask_ollama(
                "Напиши код на Python для чтения JSON.",
                "http://localhost:11434",
                "qwen3.5:4b",
            )
            self.assertFalse(ollama_request.call_args.args[2]["think"])
            code_options = ollama_request.call_args.args[2]["options"]
            Brain._ask_ollama(
                "Расскажи, что такое JSON.",
                "http://localhost:11434",
                "qwen3.5:4b",
            )
            general_options = ollama_request.call_args.args[2]["options"]

        self.assertGreater(code_options["num_predict"], general_options["num_predict"])

    def test_parses_a_supported_structured_file_search_action(self):
        response = Brain._parse_reply(
            json.dumps(
                {
                    "emotion": "focused",
                    "reply": "Ищу файл.",
                    "action": {
                        "type": "search_files",
                        "query": "monthly report",
                    },
                }
            )
        )
        self.assertEqual(
            response["action"],
            {"type": "search_files", "query": "monthly report"},
        )

    def test_action_survives_the_ollama_response_pipeline(self):
        body = {
            "message": {
                "content": json.dumps(
                    {
                        "emotion": "focused",
                        "reply": "Запускаю приложение.",
                        "action": {"type": "open_app", "name": "Discord"},
                    }
                )
            }
        }
        from unittest.mock import patch

        with patch.object(Brain, "_ollama_request", return_value=body):
            response = Brain._ask_ollama(
                "Открой Discord",
                "http://localhost:11434",
                "qwen2.5:3b",
            )

        self.assertEqual(response["source"], "ollama")
        self.assertEqual(
            response["action"],
            {"type": "open_app", "name": "Discord"},
        )

    def test_rejects_unrestricted_or_malformed_actions(self):
        for action in (
            {"type": "run_command", "command": "format c:"},
            {"type": "delete_file", "path": "notes.txt"},
            {
                "type": "open_url",
                "url": "file:///C:/Users/example/secret.txt",
            },
            {
                "type": "open_app",
                "name": "Discord",
                "executable": "C:/unexpected.exe",
            },
        ):
            with self.subTest(action=action):
                with self.assertRaises(ValueError):
                    Brain._validate_action(action)


if __name__ == "__main__":
    unittest.main()
