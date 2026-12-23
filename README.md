<h1 align="center"><img src="assets/social-preview.png" width="100%" alt="NewsDesk RSS Dashboard for Windows"></h1>

[![Tests](https://github.com/StevenMcGann/NewsDesk-RSS-Dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/StevenMcGann/NewsDesk-RSS-Dashboard/actions/workflows/ci.yml)
[![CodeQL](https://github.com/StevenMcGann/NewsDesk-RSS-Dashboard/actions/workflows/codeql.yml/badge.svg)](https://github.com/StevenMcGann/NewsDesk-RSS-Dashboard/actions/workflows/codeql.yml)
[![Dependency check](https://github.com/StevenMcGann/NewsDesk-RSS-Dashboard/actions/workflows/dependencies.yml/badge.svg)](https://github.com/StevenMcGann/NewsDesk-RSS-Dashboard/actions/workflows/dependencies.yml)

NewsDesk is an open-source feed reader for Windows. It is free of charge.
It keeps your feeds, reading history, and settings on your computer.
NewsDesk has no ads or trackers.

> **Credit.** NewsDesk uses the layout and workflow of
> [RSS Dashboard for Obsidian](https://github.com/amatya-aditya/obsidian-rss-dashboard)
> by [amatya-aditya](https://github.com/amatya-aditya) as a model. The two
> projects use different code. For Obsidian, use the plugin.

## Features

- **Cards** shows articles in a grid. **List** shows one row for each article.
  **Feed** shows articles in one column.
- You can group articles by date, by feed, or by date and feed. You can collapse
  each group.
- The reader pane opens next to the article list. **Load full article** gets the
  full article if the feed gives only a preview.
- You can put feeds in folders and subfolders with drag and drop. Each folder
  shows the number of unread articles.
- You can use stars and tags with colors. You can search for articles and
  filter them by read status, date, star, or tag.
- **Save as Markdown** saves articles with YAML frontmatter. You can open these
  files in Obsidian or another application that reads Markdown.
- You can import and export feeds in the OPML file format.
- NewsDesk tries to find a feed when you enter a website address.
- NewsDesk can use Windows network methods on networks that use a proxy or
  TLS inspection. The **Automatic** mode can try more than one method.
- NewsDesk has light and dark themes and keyboard shortcuts.
- NewsDesk shows release notes and download progress for optional updates. An
  update keeps your feeds, settings, history, shortcuts, and application folder.

## Screenshots

These screenshots show NewsDesk 1.1.0 with public feeds. Click an image to see
it at full size.

**Cards** in the dark theme. The sidebar shows feed folders and unread article
counts.

[![The Cards layout and sidebar in the dark theme](assets/screenshots/cards-dark.jpg)](assets/screenshots/cards-dark.jpg)

**Reader pane.** You can read an article next to the article list. You can
also add a star or save the article as Markdown.

[![A NASA article in the reader pane next to the Cards layout](assets/screenshots/reader-dark.jpg)](assets/screenshots/reader-dark.jpg)

**List** in the light theme. You can collapse the date groups.

[![The List layout with the Today and Yesterday groups](assets/screenshots/list-light.jpg)](assets/screenshots/list-light.jpg)

## Get started

Use NewsDesk on Windows 10 or 11. It opens in Microsoft Edge. If Edge is not
available, NewsDesk uses your default browser.

1. Download `NewsDesk-<version>.zip` from the [newest release](../../releases/latest).
2. Extract the ZIP file.
3. Open the **NewsDesk** folder.
4. Double-click **Install NewsDesk**.
5. If Windows shows a publisher prompt, click **Run**.
6. At the prompt **Start NewsDesk now? (y/n)**, enter `y`.
7. Click **Add the starter feeds**, **Add a feed**, or **Import a file**.

If you got the ZIP file from the NewsDesk release page, you can prevent the
Windows publisher prompt. Do these steps before you extract the ZIP file.

1. Right-click the ZIP file.
2. Click **Properties**.
3. Select **Unblock**.
4. Click **OK**.

The installer copies NewsDesk to `%LOCALAPPDATA%\Programs\NewsDesk`. It adds a
shortcut to the desktop and a shortcut to the Start menu. The installer needs
no administrator permissions. It makes no changes to the Windows registry.

For a portable copy, double-click **Start NewsDesk** in the extracted
**NewsDesk** folder. The ZIP file contains the [user guide](USER-GUIDE.md) as
`README.md`.

## Update NewsDesk

Updates in NewsDesk are available in version 1.1.0 and newer versions.
If you use a version before 1.1.0, install the newest release from GitHub.

Click **Update** in the sidebar or in **Settings > Help** to see the release
notes. **Update and restart** starts the download. NewsDesk then does the
update checks, installs the update, and restarts. You can cancel the update
before installation starts.

NewsDesk can also update portable copies on local drives. For the applicable
conditions and the **Download manually** option, see the
[update instructions](USER-GUIDE.md#update-newsdesk).

## Privacy

- NewsDesk uses a local server. Only your computer can connect to it.
- NewsDesk downloads the feeds that you add. When you click **Load full
  article**, NewsDesk gets the full article from its website.
- Articles can contain images and media from other websites. Those websites
  get requests for their content. To stop requests for images, set
  **Hide images from websites** to on in **Settings > Reading**. You can
  continue to play audio and video in the reader pane.
- NewsDesk gets release metadata from GitHub at startup and every six hours
  while the app runs. It waits at least 15 minutes between checks at startup.
  To stop automatic checks and installations, set **Check for new versions**
  to off in **Settings > Help**.
- **Update and restart** tells NewsDesk to download and install an update.
  NewsDesk gets the ZIP file and checksum from GitHub and its asset servers.
  Release notes in NewsDesk contain only text. Automatic installations are off
  by default. You can select signed security updates or all signed stable
  updates in **Settings > Help > Automatic installation**. NewsDesk installs
  after you close all windows, and only if it has a trusted release-signing key.
  It does not send installation results to GitHub.
- **Test connection** in **Settings > Connection** uses one test feed from
  Ars Technica.
- The default folder for your feeds, articles, and settings is `%APPDATA%\NewsDesk`.
  NewsDesk does not send this data to an external service. It has no user
  accounts, ads, or tracking.

## Report a problem or request a change

Use GitHub Issues to report a problem, get help, or request a change.
[Open an issue](https://github.com/StevenMcGann/NewsDesk-RSS-Dashboard/issues/new).

For a problem report, include this information.

- The NewsDesk version
- The steps that caused the problem
- The error messages, if any

If a feed does not update, include its address if the address is public. Open
**Settings > Connection**. Click **Test connection**. Add a screenshot of the
result to the issue.

Remove private feed addresses, access tokens, and personal data from error
messages and screenshots before you post them.

Use the private reporting procedure in [SECURITY.md](SECURITY.md) for security
problems.

## For developers

Run NewsDesk from source with this command.

```powershell
py -3 app\launcher.py
```

Run the tests with this command.

```powershell
py -3 -m unittest discover -s tests -t tests
```

Build and test the portable ZIP file with this command.

```powershell
pwsh -File .\build_portable.ps1 -Test
```

For the design and security model, see the [architecture guide](docs/ARCHITECTURE.md).

## License

[MIT](LICENSE) © 2026 Stephen McGann. Each third-party component uses its own
license. See [THIRD-PARTY.md](THIRD-PARTY.md).
