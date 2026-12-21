"""Regression tests for public radio acceptance, without a live IMVU session."""
import subprocess
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from bot.imvu_web_controller import IMVUWebController
from radio_server.cloudflare import CloudflareTunnel


class TunnelValidationTests(unittest.TestCase):
    # MPEG-1 Layer III, 128 kbps, 44.1 kHz. Frame length = 417 bytes.
    # The probe checks frame headers; it doesn't decode the payload.
    sample = (bytes.fromhex("fffb9000") + b"\0" * 413) * 3

    def probe(self, body, content_type, status="200", returncode=28):
        tunnel = CloudflareTunnel()
        tunnel.running = True

        def fake_curl(command, **kwargs):
            Path(command[command.index("--output") + 1]).write_bytes(body)
            return subprocess.CompletedProcess(
                command, returncode, status + "\n" + content_type, ""
            )

        with patch("radio_server.cloudflare.subprocess.run", side_effect=fake_curl):
            return tunnel._probe_stream_with_fresh_process("https://radio.example.com/stream.mp3")

    def test_valid_continuous_mp3(self):
        self.assertTrue(self.probe(self.sample, "audio/mpeg")[0])

    def test_html_is_not_audio(self):
        self.assertFalse(self.probe(b"<html>" + b"x" * 5000, "text/html")[0])

    def test_mislabeled_html_is_not_audio(self):
        self.assertFalse(self.probe(b"<html>" + b"x" * 5000, "audio/mpeg")[0])

    def test_http_failure_is_not_ready(self):
        self.assertFalse(self.probe(self.sample, "audio/mpeg", status="503", returncode=22)[0])

    def test_empty_or_truncated_stream_is_not_ready(self):
        self.assertFalse(self.probe(self.sample[:100], "audio/mpeg")[0])


class IMVURadioAcceptanceTests(unittest.TestCase):
    url = "https://radio.example.com/stream.mp3"

    def controller(self):
        controller = IMVUWebController()
        controller.page = MagicMock()
        controller._radio_controls_are_visible_now = MagicMock(return_value=True)
        controller.get_current_stream_url = MagicMock(return_value=self.url)
        controller.set_stream_url = MagicMock()
        controller.click_load = MagicMock()
        controller.dismiss_radio_stream_error = MagicMock(return_value=True)
        controller.restore_chat_panel = MagicMock()
        return controller

    def test_delayed_imvu_error_is_not_success(self):
        controller = self.controller()
        controller.radio_stream_error_dialog_visible = MagicMock(side_effect=[False, False, True])
        with self.assertRaisesRegex(RuntimeError, "IMVU rejected"):
            controller.load_stream(self.url)
        controller.dismiss_radio_stream_error.assert_called_once()
        controller.restore_chat_panel.assert_called_once()

    def test_no_imvu_error_and_matching_url_acknowledges_load(self):
        controller = self.controller()
        controller.radio_stream_error_dialog_visible = MagicMock(return_value=False)
        self.assertTrue(controller.load_stream(self.url)["loaded"])
        controller.restore_chat_panel.assert_called_once()

    def test_preexisting_modal_dismissed_before_load(self):
        controller = self.controller()
        controller.radio_stream_error_dialog_visible = MagicMock(side_effect=[True] + [False] * 25)
        self.assertTrue(controller.load_stream(self.url)["loaded"])
        controller.dismiss_radio_stream_error.assert_called_once()
