"""User-initiated preparation and handoff to a verified external update worker."""
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import config
import update_signature
from update_download import ReleaseDownloader, UpdateCancelled
from update_package import (TERMINAL, cache_root, eligibility, extract_package, parse_version,
                            proof, read_job, verify_checksum, verify_file, write_record)

log = logging.getLogger(__name__)
ACTIVE = {"checking", "downloading", "verifying", "staging", "preparing", "restarting"}
AUTO_RETRY_SECONDS = 6 * 3600


class UpdateManager:
    def __init__(self, checker, data_dir, root=None, handoff=None, launch=None):
        self.checker, self.data_dir = checker, Path(data_dir).resolve()
        self.root = Path(root or config.ROOT_DIR).resolve()
        self.launch = launch or {"port": 47821, "stay": False}
        self._lock = threading.RLock()
        self._cancel = threading.Event()
        self._job = None
        self._worker = None
        self._app = None
        self._thread = None
        self._automatic_checked = {}
        self.handoff = Path(handoff).resolve() if handoff else None
        if self.handoff is None:
            try:
                result = json.loads((self.data_dir / "update-result.json").read_text(encoding="utf-8"))
                previous = Path(result["job"])
                record = read_job(previous)
                # Report a finished update only to the version it left running. After a
                # manual reinstall, an old rollback notice would wrongly say it failed.
                running = {"committed": record.get("version"),
                           "rolled_back": record.get("previous_version")}.get(record.get("phase"))
                if Path(record["target"]).resolve() == self.root and running == config.VERSION:
                    self.handoff = previous
            except (OSError, ValueError, KeyError, TypeError):
                pass
        self.health_mode = False
        self._inherit_windows = bool(handoff)
        if handoff:
            record = read_job(self.handoff)
            starting = record.get("phase") == "starting" and record["version"] == config.VERSION
            recovering = record.get("phase") == "rolled_back" and record.get("previous_version") == config.VERSION
            if Path(record["target"]).resolve() != self.root or not (starting or recovering):
                raise ValueError("The update startup context does not match this application")
            self.health_mode = starting
        checker.manager = self
        self._eligibility = self._installation_reason()

    def _installation_reason(self):
        reason = eligibility(self.root, sys.executable)
        if self.data_dir.is_relative_to(self.root):
            return "Copies storing data inside the application folder use manual updates"
        try:
            if hasattr(self.checker.settings, "save_folder") and self.checker.settings.save_folder().resolve().is_relative_to(self.root):
                return "Copies saving Markdown inside the application folder use manual updates"
        except (OSError, ValueError, RuntimeError):
            return "The save-folder location could not be checked; use a manual update"
        return reason

    def attach(self, app):
        self._app = app

    def inherit_windows(self, port):
        if self._inherit_windows:
            record = read_job(self.handoff)
            windows = record.get("window_ids", [])
            if record.get("automatic") is True and record.get("stay") is True and not windows:
                # --stay persists across a signed update. The durable handoff
                # proves the previous process had no registered reader open.
                self._app.windows.inherit_closed()
            elif record.get("port") == port:
                self._app.windows.inherit(windows)

    def status(self):
        reason = self._eligibility
        with self._lock:
            job = dict(self._job) if self._job else None
        result = None
        if self.handoff and not self.health_mode:
            try:
                record = read_job(self.handoff)
                if record.get("phase") in ("committed", "rolled_back"):
                    result = {"id": record["id"], "phase": record["phase"], "version": config.VERSION}
            except (OSError, ValueError):
                pass
        return {"can_update": reason is None and self.checker.candidate() is not None,
                "eligibility_reason": reason, "job": job, "last_result": result,
                "automatic_signing_ready": update_signature.signing_ready()}

    def reconnect(self, port):
        if self.handoff:
            try:
                record = read_job(self.handoff)
                phase = record.get("phase")
                if phase in ("starting", "committed", "rolled_back"):
                    if phase == "committed" and self.health_mode:
                        phase = "starting"
                    return {"id": record["id"], "version": config.VERSION, "port": port, "phase": phase,
                            "proof": proof(record["nonce"], record["id"], config.VERSION, port, phase)}
            except (OSError, ValueError):
                pass
        return None

    def _set(self, **values):
        with self._lock:
            self._job.update(values)

    def _auto_mode(self):
        settings = self.checker.settings
        if not settings.get("check_updates"):
            return "notify"
        return settings.get("automatic_updates")

    def _require_automatic(self, kind=None, check_window=True):
        mode = self._auto_mode()
        if (not update_signature.signing_ready()
                or (check_window and not self._app.windows.closed_for_update())
                or mode not in ("security", "all") or (kind == "regular" and mode != "all")):
            raise UpdateCancelled("Automatic installation no longer meets the selected conditions")

    def _automatic_attempts(self):
        attempt = self.data_dir / "automatic-update-attempt.json"
        try:
            history = json.loads(attempt.read_text(encoding="utf-8"))
            versions = history["versions"]
        except FileNotFoundError:
            return []
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError("Invalid local automatic update history; use manual update") from error
        if not isinstance(versions, list) or any(not isinstance(value, str) or not parse_version(value)
                                                 for value in versions):
            raise ValueError("Invalid local automatic update history; use manual update")
        pending = history.get("pending")
        if pending is not None:
            if (not isinstance(pending, dict) or not isinstance(pending.get("version"), str)
                    or not parse_version(pending["version"]) or not isinstance(pending.get("id"), str)
                    or not re.fullmatch(r"[0-9a-f]{32}", pending["id"])):
                raise ValueError("Invalid pending automatic update; use manual update")
            # Reconcile a split write from the durable job record. A prepared
            # or cancelled job has not authorized replacement. An unreadable
            # record is not proof of either outcome; refuse automatic retry.
            job = read_job(cache_root().resolve() / pending["id"] / "job.json")
            if (job["version"] != pending["version"] or job.get("automatic") is not True
                    or Path(job["target"]).resolve() != self.root
                    or Path(job["data_dir"]).resolve() != self.data_dir):
                raise ValueError("Pending automatic update does not match this installation")
            phase = job.get("phase")
            if job.get("handoff_committed") is True:
                if phase not in ("handoff", "installing", "starting", "committed", "rolled_back", "failed"):
                    raise ValueError("Invalid durable automatic handoff")
                if pending["version"] not in versions:
                    versions.append(pending["version"])
            elif phase not in ("prepared", "cancelled", "failed"):
                raise ValueError("Automatic handoff state is uncertain; use manual update")
        return versions

    def _persist_handoff(self, job_path, record, automatic):
        """Journal intent before the atomic job write, then return final history."""
        final_history = None
        if automatic:
            versions = self._automatic_attempts()
            if record["version"] in versions:
                raise UpdateCancelled("This automatic update was already tried; use manual update")
            versions = versions[-127:]
            write_record(self.data_dir / "automatic-update-attempt.json",
                         {"versions": versions,
                          "pending": {"id": record["id"], "version": record["version"]}})
            final_history = {"versions": [*versions, record["version"]]}
            record["handoff_committed"] = True
        try:
            write_record(job_path, record)
        except Exception:
            # The old durable record remains prepared. Do not carry the
            # committed marker into a subsequent cancellation record.
            record.pop("handoff_committed", None)
            raise
        return final_history

    def try_automatic_on_close(self):
        """Called only after every window explicitly closed and close grace elapsed."""
        try:
            self._require_automatic()
            if self.health_mode:
                return False
            candidate = self.checker.candidate()
            version = parse_version(candidate.get("version")) if candidate else None
            identity = candidate.get("identity") if candidate else None
            if (not candidate or not isinstance(candidate.get("signed"), dict)
                    or not isinstance(identity, str) or len(identity) != 64
                    or not version or version <= parse_version(config.VERSION)):
                return False
            with self._lock:
                now = time.monotonic()
                self._automatic_checked = {key: ts for key, ts in self._automatic_checked.items()
                                           if now - ts < AUTO_RETRY_SECONDS}
                if (self._job and self._job["phase"] in ACTIVE
                        or candidate["identity"] in self._automatic_checked
                        or candidate["version"] in self._automatic_attempts()
                        or self._installation_reason()):
                    return False
                # Bound pre-handoff retries even when --stay keeps this process
                # alive. Authenticated durable handoffs never retry automatically.
                self._automatic_checked[candidate["identity"]] = now
                self.start(candidate["identity"], automatic=True)
            return True
        except (OSError, ValueError, UpdateCancelled):
            log.info("Automatic installation was skipped; manual installation is still available")
            return False

    def start(self, identity, automatic=False):
        if self.health_mode:
            raise ValueError("Wait for the current update to finish starting")
        if not isinstance(identity, str) or len(identity) != 64:
            raise ValueError("Choose a verified release first")
        reason = self._installation_reason()
        if reason:
            raise ValueError(reason)
        with self._lock:
            if self._job and self._job["phase"] in ACTIVE:
                return dict(self._job)
            self._cancel = threading.Event()
            candidate = self.checker.candidate()
            if not candidate or candidate["identity"] != identity:
                raise ValueError("Check the latest release before updating")
            if automatic:
                self._require_automatic()
                if not candidate.get("signed"):
                    raise ValueError("Automatic installation requires a signed release")
            self._job = {"id": secrets.token_hex(16), "phase": "checking", "bytes": 0,
                         "total": 0, "error": None, "can_cancel": True}
            self._job["automatic"] = bool(automatic)
            self._job["version"] = candidate["version"]
            self._job["reconnect"] = {"id": self._job["id"], "nonce": secrets.token_hex(32),
                                      "version": candidate["version"], "previous_version": config.VERSION,
                                      "port": self._app.port}
            self._app.windows.hold_update(True)
            self._thread = threading.Thread(target=self._prepare, args=(identity,), name="update-prepare", daemon=True)
            self._thread.start()
            return dict(self._job)

    def cancel(self):
        with self._lock:
            if self._job and self._job["phase"] in ACTIVE:
                if not self._job["can_cancel"]:
                    raise ValueError("The update is being installed; wait for the restart")
                self._cancel.set()
            return dict(self._job) if self._job else None

    def cancel_for_quit(self):
        self.cancel()

    def _check_cancel(self):
        if self._cancel.is_set():
            raise UpdateCancelled("Update cancelled")

    def _prepare(self, identity):
        directory = None
        handed_off = False
        paused = False
        record = None
        automatic = self._job["automatic"]
        kind = None
        try:
            self.checker.check()  # Cached metadata can never authorize execution.
            candidate = self.checker.candidate()
            if not candidate or candidate["identity"] != identity or parse_version(candidate["version"]) <= parse_version(config.VERSION):
                raise ValueError("The release changed. Check again and review its notes before updating")
            self._check_cancel()
            base = cache_root().resolve()
            base.mkdir(parents=True, exist_ok=True)
            directory = base / self._job["id"]
            directory.mkdir()
            write_record(directory / "owner.json", {"id": directory.name, "target": str(self.root)})
            archive, checksum = directory / candidate["archive"]["name"], directory / candidate["checksum"]["name"]
            downloader = ReleaseDownloader(self.checker.fetcher)
            if automatic:
                self._require_automatic()
                signed = candidate.get("signed")
                if not signed:
                    raise ValueError("Automatic installation requires a signed release")
                manifest_path, sig_path = directory / signed["manifest"]["name"], directory / signed["signature"]["name"]
                for target, asset, limit in ((manifest_path, signed["manifest"], update_signature.MANIFEST_LIMIT),
                                             (sig_path, signed["signature"], update_signature.SIGNATURE_LIMIT)):
                    downloader.download(asset["url"], target, asset["size"], self._cancel, limit=limit)
                    verify_file(target, asset)
                kind = update_signature.verify_manifest(manifest_path.read_bytes(), sig_path.read_bytes(), candidate)
                self._require_automatic(kind)
                if candidate["version"] in self._automatic_attempts():
                    raise UpdateCancelled("This automatic update was already tried; use manual update")
            self._set(phase="downloading", version=candidate["version"], total=candidate["archive"]["size"])
            downloader.download(candidate["archive"]["url"], archive, candidate["archive"]["size"], self._cancel,
                                lambda n: self._set(bytes=n))
            downloader.download(candidate["checksum"]["url"], checksum, candidate["checksum"]["size"], self._cancel, limit=4096)
            self._set(phase="verifying")
            verify_file(archive, candidate["archive"])
            verify_file(checksum, candidate["checksum"])
            verify_checksum(checksum, candidate["archive"])
            self._check_cancel()
            self._set(phase="staging")
            payload = extract_package(archive, directory / "extracted", candidate["version"], self._cancel)
            # Reserve room on the destination volume as well as the cache volume.
            expanded = sum(p.stat().st_size for p in payload.rglob("*") if p.is_file())
            if shutil.disk_usage(self.root.parent).free < expanded * 2 + 64 * 1024 * 1024:
                raise ValueError("There is not enough space beside the application to install this update")
            nonce = self._job["reconnect"]["nonce"]
            record = {"format": 1, "id": directory.name, "nonce": nonce, "target": str(self.root),
                      "payload": str(payload), "data_dir": str(self.data_dir), "version": candidate["version"],
                      "previous_version": config.VERSION, "parent_pid": os.getpid(), "phase": "prepared",
                      "port": self._app.port, "stay": bool(self.launch.get("stay")), "automatic": automatic}
            job_path = directory / "job.json"
            write_record(job_path, record)
            with (directory / "worker.log").open("ab") as worker_log:
                self._worker = subprocess.Popen(
                    [str(payload / "python" / "pythonw.exe"), "-B", str(payload / "app" / "update_worker.py"), str(job_path)],
                    cwd=directory, stdin=subprocess.DEVNULL, stdout=worker_log, stderr=worker_log,
                    creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
            self._set(phase="preparing")
            deadline = time.monotonic() + 60
            while True:
                self._check_cancel()
                try:
                    ready = json.loads((directory / "worker.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    ready = {}
                if ready.get("phase") == "ready":
                    break
                if ready.get("phase") == "failed" or self._worker.poll() is not None or time.monotonic() >= deadline:
                    raise ValueError("The update helper could not prepare this release")
                time.sleep(.1)
            # Stop accepting normal API calls before making a consistent snapshot.
            if automatic:
                self._require_automatic(kind)
            self._app.maintenance = True
            paused = True
            if not self._app.refresher.pause(120) or not self._app.wait_idle(120):
                raise ValueError("The app is still finishing work; try the update again later")
            self._check_cancel()
            reason = self._installation_reason()  # Settings can change during download.
            if reason:
                raise ValueError(reason)
            backup = directory / "data-backup"
            backup.mkdir()
            with self._app.store.lock, self._app.settings._lock:
                snapshot = sqlite3.connect(str(backup / "dashboard.db"))
                try:
                    self._app.store.db.backup(snapshot)
                finally:
                    snapshot.close()
                settings = self.data_dir / "settings.json"
                if settings.exists():
                    shutil.copy2(settings, backup / "settings.json")
                write_record(backup / "manifest.json", {"settings_present": settings.exists()})
            def commit_handoff(window_ids):
                nonlocal handed_off
                record["phase"] = "handoff"
                record["window_ids"] = window_ids
                final_history = self._persist_handoff(job_path, record, automatic)
                handed_off = True
                if final_history is not None:
                    try:
                        write_record(self.data_dir / "automatic-update-attempt.json", final_history)
                    except OSError:
                        # The handoff is already durable. The pending entry
                        # will be reconciled from job.json on the next startup.
                        log.warning("Automatic update history will be reconciled on the next check")
                # The reconnect nonce is not the API launch token.
                self._set(phase="restarting", can_cancel=False,
                          reconnect={"id": record["id"], "nonce": nonce, "version": record["version"],
                                     "previous_version": config.VERSION, "port": self._app.port})

            with self._lock:
                self._check_cancel()
                if automatic:
                    self._require_automatic(kind, check_window=False)
                    # Both the closed-reader check and the durable transition
                    # occur under the same lock as window registration.
                    if not self._app.windows.commit_closed_handoff(lambda: commit_handoff([])):
                        raise UpdateCancelled("A reader opened before the automatic update could install")
                else:
                    commit_handoff(self._app.windows.open_ids())
            # Give foreground windows one status poll to save their view/context.
            time.sleep(2)
            self._app.windows.request_quit()
        except Exception as error:
            cancelled = isinstance(error, UpdateCancelled)
            self._set(phase="cancelled" if cancelled else "failed", can_cancel=False,
                      error=None if cancelled else (str(error) if isinstance(error, ValueError) else
                                                  "The update could not be prepared; see app.log. Your current copy is unchanged."))
            if not cancelled:
                log.exception("Update preparation failed")
            if record and not handed_off:
                record["phase"] = "cancelled"
                write_record(directory / "job.json", record)
        finally:
            if not handed_off:
                if paused:
                    self._app.maintenance = False
                    self._app.refresher.resume()
                self._app.windows.hold_update(False)
                if directory and self._cancel.is_set() and self._worker is None:
                    if directory.parent == cache_root().resolve() and directory.name == self._job["id"]:
                        shutil.rmtree(directory)
                # The staged runtime may still be held by its worker. Preserve
                # these owned files for the next safe cleanup/recovery attempt.

    def activate_after_commit(self, start_services):
        deadline = time.monotonic() + 120
        while self.health_mode:
            try:
                record = read_job(self.handoff)
                if record.get("phase") == "committed":
                    self._app.maintenance = False
                    self._app.windows.hold_update(False)
                    self._app.windows.reset_startup()
                    start_services()
                    self.health_mode = False
                    return
            except (OSError, ValueError):
                log.exception("Could not read update startup status")
            if time.monotonic() >= deadline:
                log.error("Update startup was not committed; stopping the read-only replacement. Recovery files were preserved.")
                self._app.windows.request_quit()
                return
            time.sleep(.2)
