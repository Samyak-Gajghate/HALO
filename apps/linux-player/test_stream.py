"""Offline range checks. Run with the same Python packages as stream.py."""
import unittest
from unittest.mock import Mock, MagicMock, patch

import stream


class RangeTests(unittest.TestCase):
    def setUp(self):
        self.track = dict(url="https://example.org/test", http_headers={}, filesize=100)
        self.client = Mock()

    def response(self, code, body, content_range="bytes 10-12/100"):
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = code
        response.headers = {"Content-Range": content_range}
        response.read.return_value = body
        return response

    @patch("stream.time.sleep")
    def test_timeout_and_truncated_read(self, sleep):
        self.client.urlopen.side_effect = [TimeoutError(), self.response(206, b"a"),
                                           self.response(206, b"abc")]
        self.assertEqual(stream.read_range(self.client, self.track, 10, 13), b"abc")
        self.assertEqual(sleep.call_count, 2)

    @patch("stream.time.sleep")
    def test_reject_full_and_wrong_range(self, sleep):
        for response in [self.response(200, b"abc"), self.response(206, b"abc", "bytes 0-2/100")]:
            self.client.urlopen.return_value = response
            with self.assertRaises(ValueError):
                stream.read_range(self.client, self.track, 10, 13)
            response.read.assert_not_called()

    @patch("stream.time.sleep")
    def test_no_repeat_for_expired_link(self, sleep):
        error = OSError()
        error.status = 403
        self.client.urlopen.side_effect = error
        with self.assertRaises(OSError):
            stream.read_range(self.client, self.track, 10, 13)
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
