"""Regression tests for public radio acceptance, without a live IMVU session."""
import subprocess
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from bot.imvu_web_controller import IMVUWebController
from radio_server.cloudflare import CloudflareTunnel


class TunnelURLSelectionTests(unittest.TestCase):
    def setUp(self):
        self.tunnel = CloudflareTunnel()
        self.tunnel._tunnel_provider = "Cloudflare quick tunnel"

    def test_admin_banner_is_ignored(self):
        self.assertEqual(self.tunnel._candidate_from_output(
            "To manage custom domains go to https://admin.localhost.run/"
        ), "")

    def test_other_banner_urls_are_ignored(self):
        for line in ("https://localhost.run/docs/",
                     "https://twitter.com/localhost_run",
                     "Visit https://nextfe.localhost.run"):
            self.assertEqual(self.tunnel._candidate_from_output(line), "")

    def test_localhost_run_forwarding_announcement_is_ignored(self):
        self.assertEqual(self.tunnel._candidate_from_output(
            "937b45dd3c3a58.lhr.life tunneled with tls termination, https://937b45dd3c3a58.lhr.life"
        ), "")

    def test_admin_not_accepted_even_with_forwarding_words(self):
        self.assertEqual(self.tunnel._candidate_from_output(
            "admin.localhost.run tunneled with tls termination, https://admin.localhost.run"
        ), "")

    def test_mismatched_hostname_is_rejected(self):
        self.assertEqual(self.tunnel._candidate_from_output(
            "abcdefghijkl.lhr.life tunneled with tls termination, https://admin.localhost.run"
        ), "")

    def test_quick_tunnel_ignores_docs_and_accepts_assigned_host(self):
        self.tunnel._tunnel_provider = "Cloudflare quick tunnel"
        self.assertEqual(self.tunnel._candidate_from_output("https://trycloudflare.com"), "")
        self.assertEqual(self.tunnel._candidate_from_output("| https://blue-radio.trycloudflare.com |"),
                         "https://blue-radio.trycloudflare.com")

    def test_named_tunnel_uses_config_not_logs(self):
        self.tunnel._named_tunnel_url = "https://my-radio.example.com"
        self.assertEqual(self.tunnel._candidate_from_output(
            "abcdef.lhr.life tunneled with tls termination, https://abcdef.lhr.life"
        ), "")


class TunnelStartupTests(unittest.TestCase):
    def test_stalled_process_is_terminated(self):
        tunnel = CloudflareTunnel()
        tunnel.running = True
        tunnel._tunnel_provider = "Cloudflare quick tunnel"
        process = MagicMock()
        process.poll.return_value = None
        tunnel.process = process
        tunnel._startup_timed_out(process)
        process.terminate.assert_called_once()

    def test_ready_or_old_process_not_terminated(self):
        tunnel = CloudflareTunnel()
        tunnel.running = True
        process = MagicMock()
        process.poll.return_value = None
        tunnel.process = process
        tunnel._ready_emitted = True
        tunnel._startup_timed_out(process)
        process.terminate.assert_not_called()
        tunnel._ready_emitted = False
        tunnel.process = MagicMock()
        tunnel._startup_timed_out(process)
        process.terminate.assert_not_called()

    def test_old_no_url_watchdog_does_not_kill_new_candidate(self):
        tunnel = CloudflareTunnel()
        tunnel.running = True
        process = MagicMock()
        process.poll.return_value = None
        tunnel.process = process
        tunnel._candidate_url = "https://new.trycloudflare.com"
        tunnel._startup_timed_out(process, "")
        process.terminate.assert_not_called()

    def test_initial_start_and_every_retry_use_only_cloudflare(self):
        for attempt in (0, 1, 2, 3, 4, 5):
            with self.subTest(attempt=attempt):
                tunnel = CloudflareTunnel()
                tunnel._reconnect_attempts = attempt
                process = MagicMock()
                with (
                    patch.object(tunnel, "_load_named_tunnel_config", return_value=None),
                    patch("radio_server.cloudflare.shutil.which", return_value="ssh.exe"),
                    patch("radio_server.cloudflare.get_cloudflared_path", return_value="cloudflared.exe"),
                    patch("radio_server.cloudflare.subprocess.Popen", return_value=process) as popen,
                    patch("radio_server.cloudflare.threading.Timer"),
                    patch("radio_server.cloudflare.threading.Thread"),
                ):
                    self.assertTrue(tunnel.start(_retry=attempt > 0))
                    self.assertEqual(tunnel._tunnel_provider, "Cloudflare quick tunnel")
                    self.assertEqual(popen.call_args.args[0][0], "cloudflared.exe")
                    self.assertIn(tunnel.local_url, popen.call_args.args[0])
                    self.assertNotIn("nokey@localhost.run", popen.call_args.args[0])

    def test_missing_cloudflared_never_falls_back_to_ssh(self):
        tunnel = CloudflareTunnel()
        with (
            patch.object(tunnel, "_load_named_tunnel_config", return_value=None),
            patch("radio_server.cloudflare.get_cloudflared_path", return_value=None),
            patch("radio_server.cloudflare.subprocess.Popen") as popen,
        ):
            self.assertFalse(tunnel.start())
            popen.assert_not_called()

class DNSValidationTests(unittest.TestCase):
    def test_google_fallback_if_system_dns_returns_nxdomain(self):
        tunnel = CloudflareTunnel()
        answers = [
            subprocess.CompletedProcess([], 1, "", "NXDOMAIN"),
            subprocess.CompletedProcess([], 0, "104.16.231.132,104.16.230.132", ""),
        ]
        with patch("radio_server.cloudflare.subprocess.run", side_effect=answers) as run:
            ok, message = tunnel._resolve_with_fresh_process("radio.trycloudflare.com")
        self.assertTrue(ok)
        self.assertIn("8.8.8.8", message)
        self.assertIn("8.8.8.8", run.call_args.args[0][-1])

    def test_non_ip_output_does_not_count_as_dns_answer(self):
        tunnel = CloudflareTunnel()
        result = subprocess.CompletedProcess([], 0, "not found", "")
        with patch("radio_server.cloudflare.subprocess.run", return_value=result):
            self.assertFalse(tunnel._resolve_with_fresh_process("radio.trycloudflare.com")[0])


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

    def test_530_is_not_audio_even_if_body_has_bytes(self):
        ok, message = self.probe(b"<html>" + b"x" * 7721, "text/html", status="530", returncode=22)
        self.assertFalse(ok)
        self.assertIn("530", message)

    def test_empty_or_truncated_stream_is_not_ready(self):
        self.assertFalse(self.probe(self.sample[:100], "audio/mpeg")[0])


class IMVURadioAcceptanceTests(unittest.TestCase):
    url = "https://radio.example.com/stream.mp3"

    def controller(self):
        controller = IMVUWebController()
        controller.page = MagicMock()
        controller._radio_controls_are_visible_now = MagicMock(return_value=True)
        controller.get_current_stream_url = MagicMock(return_value=self.url)
        controller._read_radio_input_passively = MagicMock(return_value=self.url)
        controller._radio_media_is_playing = MagicMock(return_value=False)
        controller.set_stream_url = MagicMock()
        controller.click_load = MagicMock()
        controller.dismiss_radio_stream_error = MagicMock(return_value=True)
        controller.restore_chat_panel = MagicMock()
        return controller

    def test_admin_portal_rejected_before_touching_imvu(self):
        controller = IMVUWebController()
        with self.assertRaisesRegex(ValueError, "admin portal"):
            controller.set_stream_url("https://admin.localhost.run/stream.mp3")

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

    def test_cleared_editor_without_rejection_is_submitted_not_error(self):
        controller = self.controller()
        controller.radio_stream_error_dialog_visible = MagicMock(return_value=False)
        controller._read_radio_input_passively.return_value = ""
        result = controller.load_stream(self.url)
        self.assertEqual(result["confirmation"], "submitted")
        self.assertEqual(result["new_url"], self.url)
        self.assertTrue(result["loaded"])
        controller.get_current_stream_url.assert_called_once()
        controller.restore_chat_panel.assert_called_once()

    def test_cleared_editor_with_active_media_is_playing(self):
        controller = self.controller()
        controller.radio_stream_error_dialog_visible = MagicMock(return_value=False)
        controller._read_radio_input_passively.return_value = ""
        controller._radio_media_is_playing.return_value = True
        self.assertEqual(controller.load_stream(self.url)["confirmation"], "playing")

    def test_changed_nonempty_editor_is_rejected(self):
        controller = self.controller()
        controller.radio_stream_error_dialog_visible = MagicMock(return_value=False)
        controller._read_radio_input_passively.return_value = "https://other.example.com/stream.mp3"
        controller.get_room_url = MagicMock(return_value="https://www.imvu.com/next/chat/room-1-1/")
        with self.assertRaisesRegex(RuntimeError, "URL changed"):
            controller.load_stream(self.url)

    def test_preexisting_modal_dismissed_before_load(self):
        controller = self.controller()
        controller.radio_stream_error_dialog_visible = MagicMock(side_effect=[True] + [False] * 25)
        self.assertTrue(controller.load_stream(self.url)["loaded"])
        controller.dismiss_radio_stream_error.assert_called_once()
