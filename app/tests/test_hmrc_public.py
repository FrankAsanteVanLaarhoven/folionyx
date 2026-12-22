import unittest
from unittest.mock import patch
import hmrc_public as feed


class PublicSources(unittest.TestCase):
    @patch("hmrc_public.build_opener")
    def test_no_user_selected_url(self, opener):
        with self.assertRaises(KeyError):
            feed.read_public("https://example.org")
        opener.assert_not_called()

    @patch("hmrc_public.build_opener")
    def test_fixed_destinations_without_session(self, opener):
        source = opener.return_value.open
        data = source.return_value.__enter__.return_value
        data.status = 200
        data.read.return_value = b"public"
        for key, url in feed.SOURCES.items():
            self.assertEqual(feed.read_public(key), "public")
            req = source.call_args.args[0]
            self.assertEqual(req.full_url, url)
            self.assertEqual(req.get_method(), "GET")
            self.assertIsNone(req.data)
            self.assertFalse(req.has_header("Cookie") or req.has_header("Authorization"))

    @patch("hmrc_public.build_opener")
    def test_failed_or_oversized_response(self, opener):
        data = opener.return_value.open.return_value.__enter__.return_value
        for status, body in [(503, b"error"), (200, b"x" * (feed.LIMIT + 1))]:
            data.status = status
            data.read.return_value = body
            with self.assertRaises(ValueError):
                feed.read_public("guide")

    def test_no_redirects(self):
        self.assertIsNone(feed.NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.org"))
