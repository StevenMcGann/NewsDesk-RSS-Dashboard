# In-app updates and release checks

The updater first ships in 1.1.0. Existing users install that version manually;
subsequent stable releases can be installed from inside NewsDesk. Checks at
startup and at six-hour intervals get release metadata. Automatic installation
is optional. There is no background service, scheduled installer or new runtime
dependency. The bundled Python runtime runs the temporary update worker.

## Trust and transaction boundaries

- Start accepts only a release identity, never a URL or installation path. Every
  update API except the public reconnect proof uses the existing launch token and
  Host/Origin validation. Release bodies are returned to the UI when the dialog opens, not
  included in recurring heartbeat responses, and rendered with `textContent`.
- The latest stable release is rechecked after confirmation. Release ID, tag, asset
  IDs, sizes, URLs and SHA-256 digests bind the selection. Both matching assets
  (`NewsDesk-<version>.zip` and `.zip.sha256`) are mandatory. The ZIP must agree with
  both GitHub's digest and the published checksum; the checksum asset's digest is
  checked too. This authenticates the repository's release over HTTPS; it is not a
  separate publisher signature.
- Downloads honor the configured Python/.NET/WinHTTP connection choice and proxy
  behavior. Each redirect is checked against an exact GitHub asset-host allowlist.
  Archive downloads have a 128 MiB cap and ten-minute deadline; feed limits remain
  unchanged. Extraction caps are 512 MiB and 4,096 entries.
- Paths, Windows device names, duplicate/case-colliding destinations, traversal,
  links, encryption, package structure and version are checked before execution.
  Destination eligibility and free space are checked before stopping NewsDesk.
- One shared job serves all windows. An update lease keeps the server alive during
  preparation. Heartbeat silence never requests update shutdown. Normal APIs pause,
  queued refreshes stop, and active refresh/API writes drain before the consistent
  SQLite/settings snapshot is taken.
- The worker runs from the verified package in the private update cache, outside
  the replaced folder. It holds a per-installation lock, waits up to 120 seconds
  for the original process handle to exit, then swaps sibling folders. Each folder
  rename is retried for up to 30 seconds while Windows reports it in use, because
  security scanners, indexers and sync clients briefly hold just-written or just-run
  files. It never terminates the original app or an unrelated process. Helper
  processes NewsDesk starts (PowerShell downloads, Edge) use their own folder as the
  working folder, so none of them keeps the application folder in use.
- The app, the worker and the restarted app coordinate through small JSON records
  that each replaces atomically. Windows refuses that replace while another process
  has the file open, and these records are polled several times a second, so each
  write retries for up to 10 seconds. While waiting for the handoff, the worker
  watches `job.json` through its folder listing and opens it only after it changes,
  because versions up to 1.1.4 write the handoff record without retrying.
- An update result is reported only by the version it left running (the new version
  after a commit, the previous one after a rollback), once across windows and
  launches. A later manual install does not repeat an old rollback notice.
- The replacement runs with user writes and background work deferred. Its instance
  PID, version and per-update HMAC proof must pass within 60 seconds. Only then is
  the transaction committed and normal work enabled. Startup/migration failure
  restores the application and SQLite/settings snapshot. A failed health-check
  child may be terminated by its owning worker before rollback.
- Existing windows keep a separate handoff nonce, verify the replacement proof,
  reload to get a new launch token and restore their view. Open document registrations
  are inherited, and each verified update reload resumes its document ID once, so
  even every window remaining suspended cannot trigger the first-window timeout.
  Ordinary reloads keep the usual fresh-document/close-tombstone behavior. The nonce is never sent
  in a public ping request. A changed port gets a fresh-window fallback.

## Automatic installation and release signing

The default setting is **Notify only**. The other settings are **Security
updates only** and **All stable updates**. Automatic installation starts only
after all registered windows explicitly close and the close delay ends.
A window that does not send a heartbeat is not a closed window. Opening a
window during preparation or changing the update settings can stop installation.
The app checks these conditions again before the handoff. The worker uses the
existing data backup, version check and rollback procedure. It does not open a
window after an automatic update.

The automatic update uses a signed manifest, not release notes, to identify a
security release. The manifest binds the repository, version, ZIP file name,
size, SHA-256, classification and minimum secure version. Windows CNG verifies an RSA-3072/SHA-256
PKCS#1 v1.5 signature with the public key in the installed code. The app checks
the manifest and signature before it downloads the ZIP. The existing checks
for the ZIP, published checksum, GitHub asset digest and package structure
still apply. The selected release must be newer than the installed version.
An unsigned or invalid manifest does not authorize automatic installation.
The existing manual update is still available.

### Prepare the trust key

Automatic installation is disabled until a reviewed bootstrap release contains
the owner's public RSA-3072 modulus in
`app/update_signature.py` (`PUBLIC_MODULUS_HEX`). The exponent must be 65537.
Use a private key stored offline and protected from other applications. Never
put the private key in Git, a release asset, an Actions log or the app.
The fixture in the tests is not a trusted release key.

Use these commands on a trusted offline release computer with OpenSSL, after
the owner prepares the key file. Verify the exact public modulus with the
owner independently before it becomes part of a bootstrap release:

```powershell
openssl rsa -in release-key.pem -modulus -noout
openssl pkey -in release-key.pem -pubout -out release-public.pem
```

Do not enable automatic installation for existing users until they manually
install the reviewed bootstrap. Do not add a key from release metadata or
from the test fixture. To change a trusted key, prepare a reviewed manual
bootstrap release. An unsigned remote key change is not permitted.

### Sign a release

After the portable build and checks pass, make the manifest from the exact
ZIP. Use `--kind security` only for a release that contains a reviewed security
fix. Use `--kind regular` for other releases. Set `--security-floor` to this
version for a security release. For a regular release, keep the minimum
secure version from the previous release. This lets users that missed a
security fix install a later signed release automatically. Use `none` only
if no minimum secure version applies. Do not change the ZIP or manifest
after signing.

```powershell
py -3.12 tools/make_release_manifest.py NewsDesk-1.2.0.zip --kind security --security-floor 1.2.0
openssl dgst -sha256 -sign release-key.pem -out NewsDesk-1.2.0.zip.release.sig NewsDesk-1.2.0.zip.release.json
openssl dgst -sha256 -verify release-public.pem -signature NewsDesk-1.2.0.zip.release.sig NewsDesk-1.2.0.zip.release.json
```

Upload the manifest and binary signature with the ZIP and its checksum to the
same release draft. Verify all four asset digests and the signature with the
pinned key before publication. Check the published assets again. Do not
publish a release as automatically installable if any check fails.

The automatic installation attempt stays in the local data folder and prevents
repeated automatic attempts for the same version after a failure or rollback.
It contains only version numbers of authenticated attempted releases. Use the manual update dialog to try again.
NewsDesk does not send installation results, settings or reading history.

## Interrupted updates

Every transaction keeps `job.json`, `worker.json`, `worker.log`, the verified
package and `data-backup` under `%LOCALAPPDATA%\NewsDesk\Updates\<job-id>`.
Application siblings are `.NewsDesk.update-<job-id>.new`, `.old` and, on rollback,
`.failed` (the prefix follows the chosen application folder name).

Automatic recovery is attempted when the worker observes failure. An interrupted
worker or unavailable/locked filesystem may require explicit recovery. Preserve
these files; do not start competing copies against the same data or delete recovery
folders. After closing NewsDesk and confirming the worker is no longer running,
use the **same staged runtime and job** in PowerShell:

```powershell
$job = "$env:LOCALAPPDATA\NewsDesk\Updates\<job-id>"
& "$job\extracted\NewsDesk\python\python.exe" -B `
  "$job\extracted\NewsDesk\app\update_worker.py" "$job\job.json" --recover
```

Recovery refuses a running application. It restores only the known database and
settings files and the previous application, leaving exported Markdown untouched.
Do not recover an already committed update; the tool treats it as complete. If
recovery fails, retain the log and folders for support. Backups can contain private
feed URLs and reading history; do not attach them to a public issue.

## Release checklist

- Run Windows unit tests on supported Python versions and CodeQL. Complete the
  portable build and the offline packaged acceptance test on Windows.
- Build with `pwsh -File .\build_portable.ps1 -Test`. Verify both the ZIP and its
  `.zip.sha256` sidecar. Upload **both** to the same GitHub release draft and
  verify that the asset API supplies matching SHA-256 digests.
- Review the release notes and current/new versions in the dialog, plain-text HTML
  escaping, progress, cancellation, and simultaneous starts from multiple windows.
- Publish the stable release once the repository owner asks to publish, the
  reviewed release PR has merged, and the checks above have passed. Verify the
  public tag and both asset digests. Use CI candidate artifacts for testing.

## Optional attended tests

When practical, test on the affected Windows PC. Check installed and portable
copies, custom paths with spaces, connection choices, retained data and shortcuts,
foreground and locked or background windows, reconnection, and rollback after
an intentional startup or database migration failure.

## Disposable acceptance test

The CI candidate artifact includes the ZIP, checksum and
`test_update_acceptance.py`. Extract the ZIP alongside the script, then run:

```powershell
& '.\NewsDesk\python\python.exe' -B '.\test_update_acceptance.py' --candidate '.\NewsDesk' --keep
& '.\NewsDesk\python\python.exe' -B '.\test_update_acceptance.py' --candidate '.\NewsDesk' --mode portable --interactive --keep
```

The first command exercises portable, installed-layout and intentional startup
failure cases using real packaged processes. It seeds disposable data and checks
reading history, stars, settings, exported files and shortcut records. The second
prints a localhost URL for attended browser checks and waits for Enter after
verification. Open the URL in two windows, choose different views, cancel once,
then update. Keep one window minimized/locked during the restart, then unlock and
verify that both reconnect. Repeat with `--mode installed` or `--mode rollback`.

This test creates fresh copies under a guarded temporary directory and substitutes
offline release/download fixtures only in those copies. It never updates your
normal installation and makes no external network requests. Its fake next version
is not a published release. Success reports are retained as `acceptance-result.json`
with `--keep`; failed fixtures are always retained. For attended download or
proxy testing, use the assets from a published release.
