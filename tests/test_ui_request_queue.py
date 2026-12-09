import queue
import unittest
from types import MethodType, SimpleNamespace
from unittest.mock import Mock, patch

from ui.main_window import MainWindow


class RequestQueueTests(unittest.TestCase):
    def setUp(self):
        self.window = SimpleNamespace(
            _request_queue=queue.Queue(maxsize=1),
            _request_active=False,
            _voice_overlay=None,
            _set_emotion=Mock(),
            _set_visualizer_mode=Mock(),
            _process_request=Mock(),
            _log=Mock(),
        )
        self.window._start_next_request = MethodType(
            MainWindow._start_next_request, self.window
        )

    def test_requests_run_one_at_a_time_in_submission_order(self):
        with patch("ui.main_window.threading.Thread") as thread:
            MainWindow._start_task(self.window, "first")
            MainWindow._start_task(self.window, "second")

            self.assertEqual(thread.call_count, 1)
            self.assertTrue(self.window._request_active)
            self.assertEqual(self.window._request_queue.queue[0], "second")

            self.window._request_active = False
            self.window._start_next_request()

            self.assertEqual(thread.call_count, 2)
            self.assertEqual(thread.call_args.kwargs["args"], ("second",))

    def test_full_request_queue_reports_rejection(self):
        with patch("ui.main_window.threading.Thread"):
            MainWindow._start_task(self.window, "first")
            MainWindow._start_task(self.window, "second")
            MainWindow._start_task(self.window, "third")

        self.window._log.assert_called_once()
        self.assertIn("Очередь приказов заполнена", self.window._log.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
