"""Automatic installation is opt-in, signed, and only after all windows close."""
import base64
import json
import hashlib
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

import _path  # noqa: F401
import config
import launcher
from lifecycle import WindowTracker, CLOSE_GRACE
import update_manager
import update_package
import update_signature
import update_worker
import updates
from test_updates import FakeFetcher, FakeSettings
from test_updater import release


def signed_release(version="99.0.0"):
    data = release(version)
    tag = data["tag_name"]
    name = f"NewsDesk-{version}.zip"
    for identifier, suffix in ((12, ".release.json"), (13, ".release.sig")):
        fixture = json.loads((Path(__file__).parent / "data" / "signed-release-fixture.json").read_text())
        content = base64.b64decode(fixture["manifest" if identifier == 12 else "signature"])
        data["assets"].append({"id": identifier, "name": name + suffix, "state": "uploaded",
                               "size": len(content), "digest": "sha256:" + hashlib.sha256(content).hexdigest(),
                               "browser_download_url": f"https://github.com/{config.GITHUB_REPO}/releases/download/{tag}/{name}{suffix}"})
    return data


class SignedManifestTest(unittest.TestCase):
    def setUp(self):
        fixture = json.loads((Path(__file__).parent / "data" / "signed-release-fixture.json").read_text())
        self.modulus = fixture["test_only_modulus"]
        self.message = base64.b64decode(fixture["manifest"])
        self.signature = base64.b64decode(fixture["signature"])
        self.candidate = update_package.release_metadata(signed_release())[1]

    def test_no_production_pin_means_no_unattended_install(self):
        with mock.patch.object(update_signature, "PUBLIC_MODULUS_HEX", ""):
            self.assertFalse(update_signature.signing_ready())
            self.assertRaises(ValueError, update_signature.verify_manifest, self.message, self.signature, self.candidate)

    @unittest.skipUnless(os.name == "nt", "CNG is a Windows provider")
    def test_real_windows_signature_and_tamper(self):
        with mock.patch.object(update_signature, "PUBLIC_MODULUS_HEX", self.modulus):
            self.assertEqual(update_signature.verify_manifest(self.message, self.signature, self.candidate), "security")
            for message, signature in ((self.message.replace(b"security", b"regular"), self.signature),
                                       (self.message, bytes([self.signature[0] ^ 1]) + self.signature[1:])):
                with self.assertRaises(ValueError):
                    update_signature.verify_manifest(message, signature, self.candidate)

    def test_verified_manifest_must_bind_archive_version_size_and_repository(self):
        with mock.patch.object(update_signature, "signing_ready", return_value=True), \
                mock.patch.object(update_signature, "_cng_verify", return_value=True):
            data = json.loads(self.message)
            for key, value in (("version", "99.0.1"), ("size", True), ("size", 4),
                               ("sha256", "0" * 64), ("repository", "other/project"),
                               ("archive", "other.zip"), ("kind", "anything"), ("format", True),
                               ("security_floor", "100.0.0"), ("security_floor", None)):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    update_signature.verify_manifest(json.dumps({**data, key: value}).encode(), self.signature, self.candidate)
            with self.assertRaises(ValueError):
                update_signature.verify_manifest(self.message[:-1] + b',"kind":"regular"}', self.signature, self.candidate)

    def test_regular_release_can_carry_a_prior_security_floor(self):
        data = json.loads(self.message)
        data.update(kind="regular", security_floor="98.0.0")
        with mock.patch.object(update_signature, "signing_ready", return_value=True), \
                mock.patch.object(update_signature, "_cng_verify", return_value=True):
            message = json.dumps(data).encode()
            self.assertEqual(update_signature.verify_manifest(message, self.signature, self.candidate), "security")
            with mock.patch.object(config, "VERSION", "98.0.0"):
                self.assertEqual(update_signature.verify_manifest(message, self.signature, self.candidate), "regular")

    def test_unsigned_or_ambiguous_sidecars_do_not_enable_automatic_install(self):
        _, first, _, _ = update_package.release_metadata(signed_release())
        self.assertIsNotNone(first["signed"])
        data = signed_release()
        data["assets"].append(data["assets"][-1])
        _, ambiguous, _, _ = update_package.release_metadata(data)
        self.assertIsNone(ambiguous["signed"])
        self.assertNotEqual(first["identity"], ambiguous["identity"])
        self.assertIsNone(update_package.release_metadata(release())[1]["signed"])


class AutomaticManagerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.settings = FakeSettings(automatic_updates="security")
        self.checker = updates.UpdateChecker(FakeFetcher(signed_release()), self.settings, self.path)
        self.checker.check()
        with mock.patch.object(update_manager, "eligibility", return_value=None):
            self.manager = update_manager.UpdateManager(self.checker, self.path, root=self.path / "app")
        self.now = 100
        self.windows = WindowTracker(clock=lambda: self.now)
        self.app = mock.Mock(port=1234, windows=self.windows)
        self.manager.attach(self.app)
        self.windows.heartbeat("reader")
        self.windows.bye("reader")
        self.now += CLOSE_GRACE

    def test_default_and_disabled_and_open_windows_skip(self):
        with mock.patch.object(update_manager, "eligibility", return_value=None), \
                mock.patch.object(update_signature, "signing_ready", return_value=True), \
                mock.patch.object(self.manager, "start") as start:
            self.settings.values["automatic_updates"] = "notify"
            self.assertFalse(self.manager.try_automatic_on_close())
            self.settings.values.update(automatic_updates="all", check_updates=False)
            self.assertFalse(self.manager.try_automatic_on_close())
            self.settings.values["check_updates"] = True
            self.windows.heartbeat("new-reader")
            self.now += 3600  # no heartbeat does not prove a window closed
            self.assertFalse(self.manager.try_automatic_on_close())
            start.assert_not_called()

    def test_only_one_attempt_per_version_and_no_unsigned_automatic_install(self):
        with mock.patch.object(update_manager, "eligibility", return_value=None), \
                mock.patch.object(update_signature, "signing_ready", return_value=True), \
                mock.patch.object(self.manager, "start") as start:
            self.assertTrue(self.manager.try_automatic_on_close())
            start.assert_called_once_with(self.checker.candidate()["identity"], automatic=True)
            self.assertFalse(self.manager.try_automatic_on_close())
            self.checker.fetcher.outcome = release("99.0.1")
            self.checker.check()
            self.assertFalse(self.manager.try_automatic_on_close())

    @unittest.skipUnless(os.name == "nt", "CNG is a Windows provider")
    def test_automatic_preparation_authenticates_before_zip_download(self):
        fixture = json.loads((Path(__file__).parent / "data" / "signed-release-fixture.json").read_text())
        content = {".release.json": base64.b64decode(fixture["manifest"]),
                   ".release.sig": base64.b64decode(fixture["signature"])}
        downloads = []
        def download(url, destination, size, cancel, *args, **kwargs):
            downloads.append(url)
            for suffix, body in content.items():
                if url.endswith(suffix):
                    destination.write_bytes(body)
                    return
            raise update_manager.UpdateCancelled("Stop before archive staging in this test")

        with mock.patch.object(update_manager, "eligibility", return_value=None), \
                mock.patch.object(update_signature, "PUBLIC_MODULUS_HEX", fixture["test_only_modulus"]), \
                mock.patch.object(update_manager, "cache_root", return_value=self.path / "cache"), \
                mock.patch.object(update_manager, "ReleaseDownloader") as downloader, \
                mock.patch.object(update_manager.subprocess, "Popen") as popen:
            downloader.return_value.download.side_effect = download
            self.assertTrue(self.manager.try_automatic_on_close())
            self.manager._thread.join(5)
            self.assertEqual(len(downloads), 3)
            self.assertTrue(downloads[2].endswith(".zip"))
            # No handoff occurred, so a cancelled/network-interrupted
            # preparation must not permanently block the signed version.
            self.assertEqual(self.manager._automatic_attempts(), [])
            popen.assert_not_called()
            self.assertEqual(self.windows.shutdown_reason(), "All registered windows closed")

    @unittest.skipUnless(os.name == "nt", "CNG is a Windows provider")
    def test_bad_signature_never_downloads_zip_or_starts_worker(self):
        fixture = json.loads((Path(__file__).parent / "data" / "signed-release-fixture.json").read_text())
        bad = base64.b64decode(fixture["signature"])
        bad = bytes([bad[0] ^ 1]) + bad[1:]
        data = signed_release()
        data["assets"][-1]["digest"] = "sha256:" + hashlib.sha256(bad).hexdigest()
        self.checker.fetcher.outcome = data
        self.checker.check()
        downloads = []
        def download(url, destination, size, cancel, *args, **kwargs):
            downloads.append(url)
            destination.write_bytes(bad if url.endswith(".sig") else base64.b64decode(fixture["manifest"]))
        with mock.patch.object(update_manager, "eligibility", return_value=None), \
                mock.patch.object(update_signature, "PUBLIC_MODULUS_HEX", fixture["test_only_modulus"]), \
                mock.patch.object(update_manager, "cache_root", return_value=self.path / "cache"), \
                mock.patch.object(update_manager, "ReleaseDownloader") as downloader, \
                mock.patch.object(update_manager.subprocess, "Popen") as popen, \
                self.assertLogs("update_manager", level="ERROR"):
            downloader.return_value.download.side_effect = download
            self.assertTrue(self.manager.try_automatic_on_close())
            self.manager._thread.join(5)
            self.assertEqual(len(downloads), 2)
            self.assertEqual(self.manager.status()["job"]["phase"], "failed")
            self.assertEqual(self.manager._automatic_attempts(), [])
            popen.assert_not_called()
            self.assertEqual(self.windows.shutdown_reason(), "All registered windows closed")

    def test_malformed_cached_metadata_cannot_stop_the_watchdog(self):
        self.checker.state["candidate"] = {"signed": {}, "version": "invalid"}
        with mock.patch.object(update_manager, "eligibility", return_value=None), \
                mock.patch.object(update_signature, "signing_ready", return_value=True):
            self.assertFalse(self.manager.try_automatic_on_close())

    def test_previous_durable_handoff_blocks_another_automatic_attempt(self):
        update_package.write_record(self.path / "automatic-update-attempt.json", {"versions": ["99.0.0"]})
        with mock.patch.object(update_manager, "eligibility", return_value=None), \
                mock.patch.object(update_signature, "signing_ready", return_value=True), \
                mock.patch.object(self.manager, "start") as start:
            self.assertFalse(self.manager.try_automatic_on_close())
            start.assert_not_called()

    def _prepared_job(self, base):
        directory = base / ("b" * 32)
        directory.mkdir(parents=True)
        record = {"format": 1, "id": directory.name, "nonce": "c" * 64, "target": str(self.manager.root),
                  "payload": str(directory / "extracted" / "NewsDesk"), "data_dir": str(self.path),
                  "version": "99.0.0", "previous_version": config.VERSION, "phase": "prepared", "automatic": True}
        path = directory / "job.json"
        update_package.write_record(path, record)
        return path, record

    def test_failed_handoff_write_preserves_automatic_retry(self):
        base = self.path / "cache"
        path, record = self._prepared_job(base)
        def failing_write(destination, value):
            if destination == path:
                raise OSError("Injected handoff replacement failure")
            update_package.write_record(destination, value)
        with mock.patch.object(update_manager, "cache_root", return_value=base), \
                mock.patch.object(update_package, "cache_root", return_value=base), \
                mock.patch.object(update_manager, "write_record", side_effect=failing_write):
            record["phase"] = "handoff"
            with self.assertRaises(OSError):
                self.manager._persist_handoff(path, record, True)
            self.assertNotIn("handoff_committed", record)
            self.assertEqual(update_package.read_job(path)["phase"], "prepared")
            self.assertEqual(self.manager._automatic_attempts(), [])
            # Even if the cancellation write fails too, the prepared record
            # permits a later session to retry. A cancellation record also does.
            record["phase"] = "cancelled"
            update_package.write_record(path, record)
            self.assertEqual(self.manager._automatic_attempts(), [])
            record["phase"] = "failed"  # worker timed out before handoff
            update_package.write_record(path, record)
            self.assertEqual(self.manager._automatic_attempts(), [])

    def test_pending_history_recovers_durable_handoff_and_rollback(self):
        base = self.path / "cache"
        path, record = self._prepared_job(base)
        with mock.patch.object(update_manager, "cache_root", return_value=base), \
                mock.patch.object(update_package, "cache_root", return_value=base):
            record["phase"] = "handoff"
            # Simulate a durable handoff followed by crash/failure to write
            # finalized history. Pending intent must still suppress retry.
            final = self.manager._persist_handoff(path, record, True)
            self.assertEqual(final, {"versions": ["99.0.0"]})
            self.assertEqual(self.manager._automatic_attempts(), ["99.0.0"])
            record["phase"] = "rolled_back"
            update_package.write_record(path, record)
            self.assertEqual(self.manager._automatic_attempts(), ["99.0.0"])

    def test_pending_history_preserves_recovery_evidence_during_cleanup(self):
        base = self.path / "cache"
        path, record = self._prepared_job(base)
        record["phase"] = "cancelled"
        update_package.write_record(path, record)
        update_package.write_record(self.path / "automatic-update-attempt.json",
                                    {"versions": [], "pending": {"id": record["id"], "version": record["version"]}})
        with mock.patch.object(update_worker, "cache_root", return_value=base), \
                mock.patch.object(update_package, "cache_root", return_value=base), \
                mock.patch.object(update_worker, "AppReplacement") as replacement:
            update_worker.cleanup_previous(self.manager.root, base / "current")
            self.assertTrue(path.is_file())
            replacement.assert_not_called()

    def test_watchdog_checks_closed_windows_in_stay_mode(self):
        app = mock.Mock()
        app.windows.shutdown_reason.side_effect = [None, "Quit requested"]
        app.windows.closed_for_update.return_value = True
        app.updates.manager.try_automatic_on_close.return_value = True
        server = mock.Mock()
        with mock.patch.object(launcher.time, "sleep"):
            launcher.watchdog(app, server, stay=True)
        app.updates.manager.try_automatic_on_close.assert_called_once_with()
        server.shutdown.assert_called_once_with()

    def test_stay_preparation_retry_is_bounded_not_permanently_disabled(self):
        with mock.patch.object(update_manager, "eligibility", return_value=None), \
                mock.patch.object(update_signature, "signing_ready", return_value=True), \
                mock.patch.object(self.manager, "start") as start, \
                mock.patch.object(update_manager.time, "monotonic", return_value=100) as clock:
            self.assertTrue(self.manager.try_automatic_on_close())
            self.assertFalse(self.manager.try_automatic_on_close())
            clock.return_value += update_manager.AUTO_RETRY_SECONDS
            self.assertTrue(self.manager.try_automatic_on_close())
            self.assertEqual(start.call_count, 2)

    def test_signed_regular_update_requires_all_mode(self):
        with mock.patch.object(update_signature, "signing_ready", return_value=True):
            self.manager._require_automatic("security")
            with self.assertRaises(update_manager.UpdateCancelled):
                self.manager._require_automatic("regular")
            self.settings.values["automatic_updates"] = "all"
            self.manager._require_automatic("regular")
            self.windows.heartbeat("new-reader")
            with self.assertRaises(update_manager.UpdateCancelled):
                self.manager._require_automatic("regular")

    def test_six_hour_interval_and_startup_guard(self):
        self.checker.state["checked_at"] = time.time() - 3600
        self.assertFalse(self.checker.due())
        self.assertTrue(self.checker.due(startup=True))
        self.checker.state["checked_at"] = time.time() - 60
        self.assertFalse(self.checker.due(startup=True))
        self.checker.state["checked_at"] = time.time() - 6 * 3600 - 1
        self.assertTrue(self.checker.due())
        self.settings.values["check_updates"] = False
        self.assertFalse(self.checker.due(startup=True))


if __name__ == "__main__":
    unittest.main()
