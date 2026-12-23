# NewsDesk RSS Dashboard user guide

NewsDesk gets new articles from your feeds and shows them in one window. It
runs on your computer.

## Install NewsDesk

1. Download `NewsDesk-<version>.zip` from the [NewsDesk release page](https://github.com/StevenMcGann/NewsDesk-RSS-Dashboard/releases/latest).
2. Extract the ZIP file.
3. Open the **NewsDesk** folder.
4. Double-click **Install NewsDesk**. The installer shows its progress.
5. If Windows shows a publisher prompt, click **Run**.
6. At the prompt **Start NewsDesk now? (y/n)**, enter `y`.
7. Click **Add the starter feeds**, **Add a feed**, or **Import a file**.

Windows can show the prompt “The publisher could not be verified. Are you
sure you want to run this software?” for a script from the internet. The
installer removes the download mark from the installed copy. Windows then
opens the installed copy from the shortcut without this prompt.

If you got the ZIP file from the NewsDesk release page, you can prevent the
Windows publisher prompt. Do these steps before you extract the ZIP file.

1. Right-click the ZIP file.
2. Click **Properties**.
3. Select **Unblock**.
4. Click **OK**.

The installer copies NewsDesk to `%LOCALAPPDATA%\Programs\NewsDesk`. It adds a
**NewsDesk** shortcut to the desktop and a **NewsDesk** shortcut to the Start
menu. The installer needs no administrator permissions. It makes no changes to
the Windows registry. After installation, you can delete the extracted folder.

For a portable copy, double-click **Start NewsDesk** in the extracted
**NewsDesk** folder.

## Stop NewsDesk

NewsDesk usually stops approximately 25 seconds after you close the last
NewsDesk window. A minimized or background window keeps NewsDesk open.
NewsDesk also keeps its session when Windows locks or goes to sleep.

1. Click the **Quit NewsDesk** power button. The button is next to **Settings**
   in the sidebar. If the sidebar is closed, the button is at the top right.
   You can also click **Quit NewsDesk** in **Settings > Help**.
2. In the **Quit NewsDesk?** dialog, click **Quit NewsDesk**.
3. Close the window.

To start NewsDesk again, use its shortcut or double-click **Start NewsDesk**
for a portable copy.

## Uninstall NewsDesk

The uninstaller removes the application and its shortcuts. It also gives you
the option to delete your feeds, settings, and reading history.

1. Stop NewsDesk.
2. Open `%LOCALAPPDATA%\Programs\NewsDesk`.
3. Double-click **Uninstall NewsDesk**.
4. At the prompt **Uninstall NewsDesk? (y/n)**, enter `y`.
5. To keep your data, enter `n` at the prompt **Delete them too? (y/n)**.
   To delete your data, enter `y` at this prompt.

The default folder for your feeds and settings is `%APPDATA%\NewsDesk`.
A new installation uses the data in this folder. To start with no data,
delete the data when you uninstall NewsDesk. Then install NewsDesk again.

## Update NewsDesk

Updates in NewsDesk are available in version 1.1.0 and newer versions.
If you use a version before 1.1.0, install the newest release from GitHub.

1. Click **Update** at the bottom of the sidebar or in **Settings > Help**.
2. Read the release notes. NewsDesk shows the version and download size.
3. Click **Update and restart**. You can read articles while NewsDesk downloads
   the update and does the update checks. You can click **Cancel update**
   until installation starts.
4. Wait for NewsDesk to restart.

The release notes in NewsDesk contain only text. **View on GitHub** opens the
release page.

After the restart, open windows reconnect. These include minimized windows
and windows that Windows paused when it locked. If the previous feed, filters,
and open article are available, NewsDesk shows them again in each window. If
another process uses the initial local port, NewsDesk opens a new window.

The update keeps your feeds, reading history, stars, and settings. It also
keeps connection settings, saved Markdown files, shortcuts, and the application
folder. An installed copy stays installed. A portable copy stays portable
without shortcuts. The update needs no administrator permissions.

NewsDesk checks for a new version at startup and every six hours while the app
runs. At startup it waits at least 15 minutes between checks. To do a check
now, click **Check now** in **Settings > Help**.

In **Settings > Help > Automatic installation**, select one of these options:

- **Notify only** (default): Click **Update and restart** to install a new version.
- **Security updates only**: Install signed updates after you close all windows
  if your version is below the minimum secure version. This can include a later
  stable release with a security fix you did not install.
- **All stable updates**: Install signed stable releases after you close all
  NewsDesk windows.

NewsDesk does not install automatically without a trusted release-signing key
and a valid signed release manifest. An unsigned version is available for
manual installation. NewsDesk does not restart a window that you have closed.
If you open a window during preparation, NewsDesk stops the automatic update
before installation. If automatic installation fails, use **Update** to check
the result and install manually. A failure before installation permits another
automatic attempt in a later session or after six hours if the app stays open
with all windows closed. After installation starts, NewsDesk does not install
the same version automatically again after a rollback.

To stop automatic checks and installations, set **Check for new versions**
to off. NewsDesk does not send your settings, feeds, reading history, or
installation results to GitHub.

### Update manually

Use a manual update in these conditions.

- The application folder is on a shared or network drive.
- The application folder is read-only.
- You run NewsDesk from a source checkout.
- The application folder contains the NewsDesk data folder.
- The release has no checksum or digest.

1. Click **Download manually** in the update dialog. If this button is not
   available, open the [newest NewsDesk release](https://github.com/StevenMcGann/NewsDesk-RSS-Dashboard/releases/latest).
2. Download `NewsDesk-<version>.zip`.
3. Extract the ZIP file.
4. Stop NewsDesk with **Settings > Help > Quit NewsDesk**.

For an installed copy, double-click **Install NewsDesk** in the new
**NewsDesk** folder.

For a portable copy, do these steps.

1. If the application folder contains your data folder, copy the data folder
   to a different location.
2. Replace the previous application with the new **NewsDesk** folder.
3. If you made a copy of the data folder, put it back in its previous location.

### Update verification and recovery

NewsDesk compares the ZIP file with the SHA-256 digest from GitHub and the
release checksum. It examines the contents of the ZIP file. It makes a backup
of the database and settings before it stops.

If the new version cannot start, NewsDesk restores the previous version and
data. NewsDesk keeps the previous application and local backup until it
installs another version that starts correctly. It uses these locations.

- `%LOCALAPPDATA%\NewsDesk\Updates` for downloads, backups, and recovery logs.
- A folder next to the application folder for the previous application.

If a power loss or a locked file stops recovery, keep these folders and the
error log. Do not delete or move these files during an update. The
[recovery instructions](https://github.com/StevenMcGann/NewsDesk-RSS-Dashboard/blob/main/docs/UPDATING.md#interrupted-updates)
give the procedure.

## Use NewsDesk

| Task | Procedure |
|---|---|
| Read an article | Click the article. It opens in the reader pane on the right. |
| Add a star to an article | Click the star button. To see articles with a star, click **Starred** in the sidebar. |
| Add a website feed | Click **Add a feed** in the sidebar. Paste the website address. NewsDesk tries to find a feed. |
| Put feeds in a folder | Click **New folder** in the sidebar. Then drag the feeds to the folder. |
| Read the full article from a preview | Click **Load full article** in the reader pane. |
| Save an article as Markdown | Click **Save as Markdown** in the reader pane. The default folder is **Documents\NewsDesk**. To change it, use **Settings > Save as Markdown > Save folder**. |
| Find articles | Use the search box. Use the filter button to select a read status, a date range, a star, or a tag. |
| Import feeds from another reader | Export an OPML file from that reader. Click **Import or export feeds** in the NewsDesk sidebar. Then click **Import from a file**. |

### Change the layout

1. Click the ☰ button at the top right.
2. Under **Layout**, select **Cards**, **List**, or **Feed**.
3. Under **Group by**, select the group type.
4. Under **Sort**, select **Newest first** or **Oldest first**.
5. Under **Size**, click **−** or **+**.

To collapse a group, click the group header. To use the default size for the
layout, click **Reset** under **Size**.

NewsDesk saves a size for each layout. The card width stays the same when you
open or close the reader pane if there is sufficient space. If there is not
sufficient space, NewsDesk decreases the card width. Titles wrap in **Cards**
and **List**.

In **List**, the size changes the text and spacing. In **Feed**, the size
changes the column width, title size, spacing, and image height.

### Keyboard shortcuts

| Key | Function |
|---|---|
| `j` | Go to the next article. |
| `k` | Go to the previous article. |
| `m` | Change the article status to read or unread. |
| `s` | Add or remove a star. |
| `/` | Open the search box. |
| `?` | Show the full list of shortcuts. |

## Troubleshooting

### The NewsDesk window does not open

1. Wait approximately 10 seconds.
2. Double-click the shortcut or **Start NewsDesk** again.

### Feeds do not update

1. Open **Settings > Connection**.
2. Click **Test connection**.
3. Open an issue on the [NewsDesk GitHub page](https://github.com/StevenMcGann/NewsDesk-RSS-Dashboard/issues).
4. Remove private data from the screenshot of the result.
5. Add the screenshot to the issue.

### The CISA feed does not download

Version 1.0.6 added CISA request headers.

1. Open **Settings > Connection**.
2. Select **Windows (WinHTTP)** in **How to download feeds**.

You can also use **Automatic**. NewsDesk usually tries WinHTTP first in this
mode. It can also use .NET or Python. NewsDesk uses the method that works for
each website again until it restarts.

### NewsDesk has stopped

Version 1.0.7 corrected a shutdown problem with background windows. If you
use a version before 1.0.7, update NewsDesk. Start it from the shortcut. If the
problem occurs again, include the related shutdown and error messages from
`app.log` in your report. Remove private feed addresses, access tokens, and
personal data from the messages before you post them.

### NewsDesk is still running

The installer or uninstaller can show the message “NewsDesk is still running.”

1. Use **Settings > Help > Quit NewsDesk**, or close all NewsDesk windows.
2. If the browser stopped because of an error, open NewsDesk again. Then use
   **Quit NewsDesk**. Do the same if NewsDesk continues to run.
3. Wait approximately 30 seconds.
4. Run the installer or uninstaller again.

## Credit

NewsDesk uses the layout and workflow of
[RSS Dashboard for Obsidian](https://github.com/amatya-aditya/obsidian-rss-dashboard)
by [amatya-aditya](https://github.com/amatya-aditya) as a model. The two
projects use different code.
