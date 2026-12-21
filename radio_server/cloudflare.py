import ipaddress
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QObject, Signal


def get_application_directory():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_cloudflared_path():
    app_directory = get_application_directory()

    bundled_path = app_directory / "bin" / "cloudflared.exe"
    if bundled_path.exists():
        return bundled_path

    development_path = app_directory / "cloudflared.exe"
    if development_path.exists():
        return development_path

    return shutil.which("cloudflared") or shutil.which("cloudflared.exe")


class CloudflareTunnel(QObject):
    tunnel_started = Signal(str)
    tunnel_stopped = Signal()
    tunnel_error = Signal(str)
    status_changed = Signal(str)

    def __init__(self):
        super().__init__()

        self.local_url = "http://127.0.0.1:8765"

        self.process = None
        self.reader_thread = None
        self.validation_thread = None

        self.public_url = ""
        self.running = False

        self._lock = threading.Lock()
        self._candidate_url = ""
        self._ready_emitted = False

        self._reconnect_attempts = 0
        self._retry_timer = None
        self._startup_timer = None
        self._stop_requested = False
        self._named_tunnel_url = ""
        self._tunnel_provider = ""

    # =========================================================
    # STATUS
    # =========================================================

    def is_running(self):
        process_running = (
            self.process is not None
            and self.process.poll() is None
            and self.running
        )
        retry_pending = (
            self._retry_timer is not None
            and self._retry_timer.is_alive()
            and not self._stop_requested
        )
        return process_running or retry_pending

    def get_public_url(self):
        with self._lock:
            return self.public_url

    def get_stream_url(self):
        public_url = self.get_public_url()
        if not public_url:
            return ""
        return public_url.rstrip("/") + "/stream.mp3"

    # =========================================================
    # START
    # =========================================================

    def start(self, _retry=False):
        if not _retry:
            self._stop_requested = False
            self._reconnect_attempts = 0
            if self._retry_timer is not None:
                self._retry_timer.cancel()
                self._retry_timer = None

        if self.is_running():
            stream_url = self.get_stream_url()
            if stream_url and self._ready_emitted:
                self.tunnel_started.emit(stream_url)
                return False
            self.status_changed.emit(
                "Public tunnel process is running; waiting for stream validation..."
            )
            return False

        try:
            named_config = self._load_named_tunnel_config()
        except (OSError, ValueError, json.JSONDecodeError) as error:
            self.tunnel_error.emit(
                "Invalid config/cloudflare_tunnels.json: " + str(error)
            )
            return False

        if named_config:
            tunnel_client = get_cloudflared_path()
            if not tunnel_client:
                self.tunnel_error.emit(
                    "cloudflared.exe is required for the configured named tunnel. "
                    "Expected bin\\cloudflared.exe."
                )
                return False
            command = [
                str(tunnel_client),
                "tunnel",
                "--no-autoupdate",
                "run",
                "--token",
                named_config["token"],
            ]
            self._named_tunnel_url = named_config["url"]
            self._tunnel_provider = "Cloudflare named tunnel"
            print(
                "[Tunnel] Starting configured named tunnel for "
                f"{self.local_url} at {self._named_tunnel_url}"
            )
        else:
            ssh_client = shutil.which("ssh")
            quick_client = get_cloudflared_path()
            self._named_tunnel_url = ""
            # First attempt is localhost.run; on a failed startup alternate
            # with the bundled account-free Cloudflare quick tunnel, if present.
            use_quick = bool(quick_client and (
                not ssh_client or self._reconnect_attempts % 2 == 1
            ))
            if use_quick:
                command = [
                    str(quick_client), "tunnel", "--url", self.local_url,
                    "--no-autoupdate",
                ]
                self._tunnel_provider = "Cloudflare quick tunnel"
            elif ssh_client:
                try:
                    port = urlparse(self.local_url).port
                except ValueError as error:
                    self.tunnel_error.emit(f"Invalid local radio URL: {error}")
                    return False
                if not port:
                    self.tunnel_error.emit(f"No port in {self.local_url}")
                    return False
                command = [
                    ssh_client,
                    "-o", "BatchMode=yes",
                    "-o", "ConnectTimeout=20",
                    "-o", "ExitOnForwardFailure=yes",
                    "-o", "ServerAliveInterval=60",
                    "-o", "ServerAliveCountMax=3",
                    "-o", "StrictHostKeyChecking=accept-new",
                    "-R", f"80:127.0.0.1:{port}",
                    "nokey@localhost.run",
                ]
                self._tunnel_provider = "localhost.run"
            else:
                self.tunnel_error.emit("Neither OpenSSH nor cloudflared.exe was found.")
                return False
            print(f"[Tunnel] Starting {self._tunnel_provider} for {self.local_url}.")

        with self._lock:
            self.public_url = ""
            self._candidate_url = ""
            self._ready_emitted = False

        self.status_changed.emit(
            f"Starting {self._tunnel_provider} for this room..."
        )

        try:
            creation_flags = 0
            if hasattr(subprocess, "CREATE_NO_WINDOW"):
                creation_flags = subprocess.CREATE_NO_WINDOW

            self.process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creation_flags,
            )
            self.running = True
            process = self.process
            if not named_config:
                self._arm_startup_timer(process, "", 75)
            self.reader_thread = threading.Thread(
                target=self._read_output,
                args=(process,),
                name="PublicTunnelOutputReader",
                daemon=True,
            )
            self.reader_thread.start()

            if named_config:
                candidate_url = named_config["url"]
                with self._lock:
                    self._candidate_url = candidate_url
                self.status_changed.emit(
                    "Named Cloudflare tunnel connected; validating its public stream..."
                )
                self.validation_thread = threading.Thread(
                    target=self._validate_candidate,
                    args=(candidate_url,),
                    name="CloudflareNamedTunnelValidator",
                    daemon=True,
                )
                self.validation_thread.start()

            return True
        except Exception as error:
            self._cancel_startup_timer()
            self.process = None
            self.running = False
            self.tunnel_error.emit(str(error))
            return False

    def _load_named_tunnel_config(self):
        """Return the named tunnel config for this radio port, if configured."""
        config_path = (
            get_application_directory()
            / "config"
            / "cloudflare_tunnels.json"
        )
        if not config_path.exists():
            return None

        with open(config_path, "r", encoding="utf-8") as config_file:
            configs = json.load(config_file)

        if not isinstance(configs, dict):
            raise ValueError("The file must contain a JSON object keyed by radio port.")

        try:
            port = str(urlparse(self.local_url).port or "")
        except ValueError as error:
            raise ValueError(f"Invalid local radio URL: {self.local_url}") from error

        config = configs.get(port)
        if config is None:
            return None
        if not isinstance(config, dict):
            raise ValueError(f"Port {port} must map to an object with token and url.")

        token = str(config.get("token") or "").strip()
        public_url = str(config.get("url") or "").strip().rstrip("/")
        parsed_url = urlparse(public_url)

        if not token:
            raise ValueError(f"Missing tunnel token for radio port {port}.")
        if (
            parsed_url.scheme != "https"
            or not parsed_url.netloc
            or self._is_service_hostname(parsed_url.hostname or "")
            or parsed_url.path not in ("", "/")
            or parsed_url.query
            or parsed_url.fragment
        ):
            raise ValueError(
                f"Port {port} url must be an HTTPS hostname, "
                "for example https://radio.example.com."
            )

        return {"token": token, "url": public_url}

    # =========================================================
    # CLOUDFLARED OUTPUT
    # =========================================================

    @staticmethod
    def _is_service_hostname(hostname):
        return hostname.lower().rstrip(".") in {
            "localhost.run", "admin.localhost.run", "www.localhost.run",
            "cd.localhost.run", "nextfe.localhost.run", "api.localhost.run",
            "lhr.life", "lhr.rocks",
        }

    def _candidate_from_output(self, line):
        """Only trust an actual SSH forwarding announcement, not the banner.

        localhost.run prints administrative and support links before it prints
        the assigned hostname. The real announcement identifies the same host
        twice: '<host> tunneled with tls termination, https://<host>'.
        """
        if self._named_tunnel_url:
            return ""  # The configured named tunnel is validated separately.
        if self._tunnel_provider == "Cloudflare quick tunnel":
            # Cloudflare emits the random trycloudflare hostname in its logs.
            # Do not accept its documentation URL or the apex service domain.
            match = re.search(r"https://([a-z0-9-]+\.trycloudflare\.com)(?=$|[\s/|])",
                              line, re.IGNORECASE)
            return "https://" + match.group(1).lower() if match else ""
        if self._tunnel_provider != "localhost.run":
            return ""
        # Strip terminal colour codes before matching the announcement.
        line = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", line).strip()
        match = re.search(
            r"(?P<host>[a-z0-9][a-z0-9.-]*)\s+tunneled\s+with\s+"
            r"[^\r\n]*?https://(?P=host)(?=$|[\s/,|])",
            line, re.IGNORECASE,
        )
        if not match:
            return ""
        hostname = match.group("host").lower()
        if self._is_service_hostname(hostname):
            return ""
        if not hostname.endswith((".lhr.life", ".localhost.run", ".lhr.rocks")):
            return ""
        return "https://" + hostname

    def _cancel_startup_timer(self):
        if self._startup_timer is not None:
            self._startup_timer.cancel()
            self._startup_timer = None

    def _arm_startup_timer(self, process, candidate_url, seconds):
        self._cancel_startup_timer()
        self._startup_timer = threading.Timer(
            seconds, self._startup_timed_out, args=(process, candidate_url)
        )
        self._startup_timer.daemon = True
        self._startup_timer.start()

    def _startup_timed_out(self, process, expected_candidate=None):
        with self._lock:
            if (self._stop_requested or not self.running or self._ready_emitted
                    or self.process is not process or process.poll() is not None
                    or (expected_candidate is not None
                        and expected_candidate != self._candidate_url)):
                return
            provider = self._tunnel_provider
            received_url = bool(self._candidate_url)
        reason = "stream did not validate" if received_url else "no public URL was assigned"
        message = f"{provider} startup timed out: {reason}; reconnecting with backup when available."
        print("[Tunnel] " + message)
        self.status_changed.emit(message)
        try:
            process.terminate()
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
        except OSError:
            pass

    def _read_output(self, process):
        try:
            if not process.stdout:
                return

            for line in process.stdout:
                if not self.running or self.process is not process:
                    break

                clean_line = line.strip()

                if clean_line:
                    print(f"[Tunnel] {clean_line}")

                candidate_url = self._candidate_from_output(clean_line)
                if not candidate_url:
                    continue

                with self._lock:
                    rotated = bool(self.public_url and candidate_url != self.public_url)
                    if rotated:
                        self.public_url = ""
                        self._ready_emitted = False
                    already_testing = (
                        candidate_url == self._candidate_url
                        and self.validation_thread is not None
                        and self.validation_thread.is_alive()
                    )
                    already_ready = (
                        candidate_url == self.public_url
                        and self._ready_emitted
                    )

                    if not already_testing and not already_ready:
                        self._candidate_url = candidate_url

                if rotated:
                    self.tunnel_stopped.emit()
                if already_testing or already_ready:
                    continue

                # A hostname is progress. Give DNS and connector registration
                # their own grace period rather than killing the new tunnel at
                # the original no-hostname deadline.
                self._arm_startup_timer(process, candidate_url, 180)
                self.status_changed.emit(
                    f"{self._tunnel_provider} URL received; allowing up to 180 seconds for DNS and MP3 validation..."
                )

                self.validation_thread = threading.Thread(
                    target=self._validate_candidate,
                    args=(candidate_url,),
                    name="CloudflareTunnelValidator",
                    daemon=True,
                )
                self.validation_thread.start()

            if self.running and self.process is process:
                # EOF can arrive just before poll() reports the exit.
                try:
                    return_code = process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    return_code = process.wait(timeout=3)
                self._cancel_startup_timer()
                self.running = False

                with self._lock:
                    self.public_url = ""
                    self._candidate_url = ""
                    self._ready_emitted = False

                # Invalidate the room's old URL even when reconnecting.
                self.tunnel_stopped.emit()
                if not self._stop_requested:
                    self._schedule_reconnect(return_code)

        except Exception as error:
            if self.running:
                self.tunnel_error.emit(str(error))

    def _schedule_reconnect(self, return_code):
        delays = (15, 30, 60, 120, 300)
        attempt = self._reconnect_attempts
        if attempt >= len(delays):
            self.tunnel_error.emit(
                f"{self._tunnel_provider or 'Public tunnel'} stopped "
                f"with exit code {return_code} after automatic reconnects. "
                "Reconnect this room from CrowBot when the tunnel service is available."
            )
            return

        self._reconnect_attempts += 1
        delay = delays[attempt]
        message = (
            f"{self._tunnel_provider or 'Public tunnel'} disconnected "
            f"(exit {return_code}); retrying in {delay} seconds "
            f"({attempt + 1}/{len(delays)})."
        )
        print(f"[Tunnel] {message}")
        self.status_changed.emit(message)
        self._retry_timer = threading.Timer(
            delay,
            self._retry_after_disconnect,
        )
        self._retry_timer.daemon = True
        self._retry_timer.start()

    def _retry_after_disconnect(self):
        self._retry_timer = None
        if self._stop_requested:
            return
        self.start(_retry=True)

    # =========================================================
    # FRESH WINDOWS DNS CHECK
    # =========================================================

    def _resolve_with_fresh_process(self, hostname):
        """Try the system DNS, Google and Cloudflare without changing Windows settings.

        A newly allocated hostname may be cached as NXDOMAIN at only one
        resolver. Require a real IP answer, then still require curl's normal
        HTTPS GET to work before advertising the URL to IMVU.
        """
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        safe_hostname = hostname.replace("'", "''")
        errors = []
        for resolver in (None, "8.8.8.8", "1.1.1.1"):
            server_arg = f"-Server '{resolver}' " if resolver else ""
            command = (
                "$ErrorActionPreference='Stop'; "
                f"$r=Resolve-DnsName -Name '{safe_hostname}' "
                f"{server_arg}-Type A -DnsOnly -ErrorAction Stop; "
                "$ips=@($r | Where-Object {$_.IPAddress} | "
                "Select-Object -ExpandProperty IPAddress); "
                "if ($ips.Count -eq 0) { exit 2 }; "
                "$ips -join ','"
            )
            label = resolver or "system DNS"
            try:
                result = subprocess.run(
                    ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                     "-Command", command],
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=6, creationflags=creation_flags,
                )
                addresses = []
                if result.returncode == 0:
                    for value in result.stdout.strip().split(","):
                        try:
                            addresses.append(str(ipaddress.ip_address(value.strip())))
                        except ValueError:
                            continue
                    if addresses:
                        return True, f"{label} resolved: " + ", ".join(addresses)
                errors.append(f"{label}: " + (result.stderr.strip().splitlines()[0]
                              if result.stderr.strip() else "no valid IP answer"))
            except (OSError, subprocess.SubprocessError) as error:
                errors.append(f"{label}: {error}")
        return False, "; ".join(errors)

    # =========================================================
    # PUBLIC STREAM CHECK IN FRESH PROCESS
    # =========================================================

    @staticmethod
    def _has_mp3_frames(data):
        """Recognize consecutive MPEG Layer III frames, not HTML/error bodies."""
        def frame_length(offset):
            if offset + 4 > len(data):
                return 0
            a, b, c, _ = data[offset:offset + 4]
            version = (b >> 3) & 3
            layer = (b >> 1) & 3
            bitrate_idx = c >> 4
            rate_idx = (c >> 2) & 3
            if (a != 0xff or b & 0xe0 != 0xe0 or version == 1
                    or layer != 1 or bitrate_idx in (0, 15) or rate_idx == 3):
                return 0
            rates = (44100, 48000, 32000)
            rate = rates[rate_idx] // {3: 1, 2: 2, 0: 4}[version]
            bitrates = ((0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
                        if version == 3 else
                        (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160))
            return (144000 if version == 3 else 72000) * bitrates[bitrate_idx] // rate + ((c >> 1) & 1)

        for offset in range(max(0, len(data) - 4)):
            length = frame_length(offset)
            if length and frame_length(offset + length):
                return True
        return False

    def _probe_stream_with_fresh_process(self, stream_url):
        """Check the public GET as a real listener: HTTPS, audio type and MP3 frames.

        A live stream intentionally times out instead of reaching EOF.
        curl exit 28 is acceptable only with a successful audio response and
        valid audio frames. A proxy's HTTP 200 HTML page is never radio-ready.
        """
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            with tempfile.TemporaryDirectory() as directory:
                body_path = Path(directory) / "sample.mp3"
                result = subprocess.run(
                    ["curl.exe", "--silent", "--show-error", "--location",
                     "--proto", "=https", "--proto-redir", "=https",
                     "--no-buffer", "--fail", "--max-time", "15", "--limit-rate", "64K",
                     "--output", str(body_path),
                     "--write-out", "%{http_code}\\n%{content_type}",
                     stream_url],
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=20, creationflags=creation_flags,
                )
                if not self.running:
                    return False, "Tunnel stopped during curl validation."
                status, _, content_type = result.stdout.strip().partition("\n")
                content_type = content_type.split(";", 1)[0].strip().lower()
                if status and status != "000" and status != "200":
                    hint = " (connector unavailable or old tunnel URL)" if status == "530" else ""
                    return False, f"Public stream HTTP status {status}{hint}; expected 200 audio"
                if result.returncode not in (0, 28):
                    return False, result.stderr.strip() or f"curl exit {result.returncode}"
                if status != "200":
                    return False, "Public stream HTTP status unknown (expected 200)"
                if content_type not in ("audio/mpeg", "audio/mp3", "audio/mpeg3", "audio/x-mp3"):
                    return False, f"Public URL returned {content_type or 'no Content-Type'}, not MP3 audio"
                data = body_path.read_bytes() if body_path.exists() else b""
                if not self._has_mp3_frames(data):
                    return False, f"Public URL returned {len(data)} bytes without consecutive MP3 frames"
                return True, f"HTTP 200, {content_type}, valid MP3 frames ({len(data)} bytes)"
        except FileNotFoundError:
            return False, "Windows curl.exe was not found."
        except (OSError, subprocess.SubprocessError) as error:
            return False, f"curl.exe validation error: {error}"

    # =========================================================
    # VALIDATION
    # =========================================================

    def _validate_candidate(self, candidate_url):
        stream_url = candidate_url.rstrip("/") + "/stream.mp3"
        hostname = urlparse(candidate_url).hostname or ""
        if self._is_service_hostname(hostname):
            self.tunnel_error.emit("Rejected management URL instead of a radio tunnel: " + candidate_url)
            return

        max_attempts = 90
        retry_delay_seconds = 1.0
        last_error = ""

        for attempt in range(1, max_attempts + 1):
            if not self.running:
                return

            with self._lock:
                if candidate_url != self._candidate_url:
                    return

            print(
                f"[Tunnel] Validation {attempt}/{max_attempts}: "
                f"fresh DNS check for {hostname}"
            )

            dns_ok, dns_message = self._resolve_with_fresh_process(hostname)

            if not dns_ok:
                last_error = dns_message
                print(
                    f"[Tunnel] Validation not ready: {last_error}"
                )

                if attempt < max_attempts:
                    time.sleep(retry_delay_seconds)

                continue

            print(f"[Tunnel] {dns_message}")
            print(
                f"[Tunnel] DNS resolved. Testing public stream: "
                f"{stream_url}"
            )

            stream_ok, stream_message = (
                self._probe_stream_with_fresh_process(stream_url)
            )

            if not stream_ok:
                last_error = stream_message
                print(
                    f"[Tunnel] Public stream not ready: {last_error}"
                )

                if attempt < max_attempts:
                    time.sleep(retry_delay_seconds)

                continue

            if not self.running:
                return

            with self._lock:
                if candidate_url != self._candidate_url:
                    return

                self.public_url = candidate_url
                self._ready_emitted = True
                self._reconnect_attempts = 0

            self._cancel_startup_timer()
            print(
                f"[Tunnel] Public stream returned audio: "
                f"{stream_message}"
            )
            print(
                "[Tunnel] Public tunnel validated successfully: "
                f"{stream_url}"
            )

            self.status_changed.emit(f"{self._tunnel_provider} ready: verified MP3 audio.")
            self.tunnel_started.emit(stream_url)
            return

        if not self.running:
            return

        with self._lock:
            if candidate_url != self._candidate_url:
                return

        message = (
            f"{self._tunnel_provider or 'Public tunnel'} is running, but its "
            "public stream did not become reachable within the validation window.\n\n"
            f"URL: {candidate_url}\n"
            f"Last error: {last_error}\n\n"
            "The tunnel was not restarted."
        )

        print(f"[Tunnel] {message}")

        self.status_changed.emit(
            "Public tunnel is running but stream validation timed out."
        )
        self.tunnel_error.emit(message)

    # =========================================================
    # STOP
    # =========================================================

    def stop(self):
        self._stop_requested = True
        self.running = False
        self._cancel_startup_timer()

        if self._retry_timer is not None:
            self._retry_timer.cancel()
            self._retry_timer = None
        self._reconnect_attempts = 0

        with self._lock:
            self.public_url = ""
            self._candidate_url = ""
            self._ready_emitted = False

        if self.process:
            try:
                self.process.terminate()
                self.process.wait(timeout=5)

            except subprocess.TimeoutExpired:
                try:
                    self.process.kill()
                    self.process.wait(timeout=2)
                except Exception:
                    pass

            except Exception:
                pass

        self.process = None
        self.reader_thread = None
        self.validation_thread = None

        self.status_changed.emit("Public tunnel stopped.")

        self.tunnel_stopped.emit()
