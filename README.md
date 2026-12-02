<p align="center">
  <img src="docs/images/banner.png" alt="Chest Tracker: a scoreboard for every Fortnite chest your group really opens" width="100%">
</p>

<p align="center">
  <a href="../../releases/latest/download/Chest-Tracker.exe"><b>Download for Windows</b></a>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <a href="#how-a-chest-gets-counted">How counting works</a>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <a href="#set-up-the-discord-bot">Set up the Discord bot</a>
</p>

<p align="center">
  <a href="../../actions/workflows/tests.yml"><img alt="Tests" src="../../actions/workflows/tests.yml/badge.svg"></a>
  <img alt="Windows 10 and 11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-161618?style=flat-square&labelColor=0A0A0B">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-161618?style=flat-square&labelColor=0A0A0B">
  <img alt="MIT license" src="https://img.shields.io/badge/License-MIT-D4AF37?style=flat-square&labelColor=0A0A0B">
</p>

Chest Tracker counts the Fortnite chests you open and can keep a shared leaderboard in Discord. It also works in local-only mode: counts stay on this PC and no Discord setup is needed.

Chest Tracker began from [Xxoris190/chest-tracker](https://github.com/Xxoris190/chest-tracker) and has since grown a lot. The original author keeps their copyright and the MIT license notice is kept (see [License](#license)).

<p align="center">
  <img src="docs/images/tracker.png" alt="Tracker dashboard with live openings, daily and session counts, and the last match's opened and broken totals" width="100%">
</p>

<sub>Screenshots show sample data.</sub>

## What it does

- **Counts real searches.** Cancelled searches and chests you only walk past don't count.
- **Shows it live.** The chest on screen lifts its lid during a search, bursts open when a chest counts, and slams shut on a cancel.
- **Works without Discord.** Your local totals and activity history work without a webhook or bot.
- **Leaderboards for your group.** Optionally connect Discord to rank everyone by chests, best match, average per match, chests opened or broken, treasures found and matches played, for this week, this season or all time, plus Fortnite wins, eliminations, K/D and win rate for players who choose to share them. The bot also answers `/chests` and `/leaderboard`.
- **Can show Fortnite stats.** Look up public Battle Royale stats by player name with an optional Fortnite-API.com key.
- **Doesn't lose chests.** If Discord can't be reached, chests are saved and sent later, and the bot catches up after being offline.
- **Works with your binds.** Use any key, a mouse button, the scroll wheel, or an Xbox-style controller button to interact.
- **Finds your screen.** It follows Fortnite to whichever monitor it's on.
- **Pause key.** Press **F9** in Fortnite to stop counting (say, in a party lobby or when you are messing about) and press it again to resume. The overlay shows PAUSED.
- **Automatic break counting.** The Tracker shows live openings and the last replay's opened and broken totals. Breaks recorded in the replay count even in matches where you only broke chests. Searching a chest and then breaking it counts once.
- **Match history and reports.** A **Report** tab shows days, weeks and months as charts and lists; click a match for its details. **Edit total...** lets you correct your total (and undo it), import from ChestCounter or the older Chest Tracker, and **Count my past replays** to fill in older matches from the replays Fortnite has kept.
- **Treasure Hunters hunt.** The **Treasures** tab shows the week's golden-chest prizes, what you've found, your chances, Treasure Hours, and your finds. Finds are read from replays, and you can tick off any the replays missed. Past weeks stay available. The hunt data comes from [ChestCounter's](https://github.com/LED-N/Fortnite-ChestCounter) content file and updates without a new release.
- **Share card.** On the Report tab, **Share card...** makes a picture of your week, last 7 days, month or season, with your totals, best match, opened and broken chests, treasures and a daily chart. Copy it, save it as a PNG, or post it straight to Discord.
- **Goals.** Set a chests-per-day goal and a chests-per-match goal. Progress bars show on the Tracker tab and the overlay, with a day streak, and a chime plays when you reach one.
- **Backups.** A daily automatic backup (last 7 kept) plus **Back up now...** and **Restore from a backup...** in **Settings**.
- **Optional chime.** A short sound when a chest is counted, for when you miss the animation. Off by default, with its own volume.
- **Optional chest map overlay.** Press a key on Fortnite's full map and the chests you've searched appear as dots on it.
- **Optional in-game overlay.** Show the chest count over Fortnite, drag it clear of your HUD in Setup, and mouse input passes through while playing. You can change its size and opacity in Setup. The overlay is excluded from the app's own screen capture, so it can't be mistaken for part of the game.

## Get started

1. Download [`Chest-Tracker.exe`](../../releases/latest/download/Chest-Tracker.exe) and open it on Windows.
2. If Windows shows "Windows protected your PC", select **More info**, then **Run anyway**. It appears because the app isn't signed with a paid certificate.
3. Turn on **Record Replays** in Fortnite. The Tracker shows the replay status and counts your opened and broken chests automatically when Fortnite saves the recording.
4. For optional live openings, use **Set up live opens** on the Tracker. Set your **Interact key**, put Fortnite in **Windowed Fullscreen**, and select **Set up prompt**. Look at a chest and press **F8**. Drag a box around the prompt to zoom in, then drag a tight box around only **SEARCH**.

To share counts with a group, add your player name and Discord webhook in **Setup**. In Discord, open the channel's **Edit Channel > Integrations > Webhooks**. The Discord bot and leaderboard are optional too.

Open **Fortnite Stats** to enter a Fortnite-API.com key, player name and account platform, then select **Refresh stats**. The page shows lifetime or current-season overall and Solo/Duo/Squad stats. Stats requests are manual; the app doesn't sign in to Epic. Fortnite-API.com is an independent, non-official service and requires its own API key for stats. You can create one at the [Fortnite-API dashboard](https://dash.fortnite-api.com/account).

To use the in-game overlay, open **Setup**, enable **Show the chest count over Fortnite**, select **Set overlay position**, and drag the badge where you want it. Select **Done positioning** before returning to Fortnite. The overlay is hidden when Fortnite isn't the active window. **Size** and **Opacity** change as you drag the sliders; the badge is only visible during **Set overlay position** or in the game. It needs Windows 10 version 2004 or newer to stay out of the app's screen reads; on older builds, keep it away from the middle of the screen.

Closing the window keeps it counting from the system tray. To exit, right-click the tray icon and select **Quit**.

<p align="center">
  <img src="docs/images/setup.png" alt="The Setup page with replay readiness, a saved SEARCH prompt, and the live prompt match bar" width="49%">
  <img src="docs/images/leaderboards.png" alt="The Leaderboards tab ranking four sample players, with their stats side by side" width="49%">
</p>

<p align="center">
  <img src="docs/images/report.png" alt="The Report tab with chests per day and the latest matches, using sample data" width="49%">
  <img src="docs/images/treasures.png" alt="The Treasures tab with a week's prizes ticked off and your chances, using sample data" width="49%">
</p>

## How a chest gets counted

Fortnite has no official way to report chest opens, so the app works it out from the screen. A chest counts about 3 seconds after you search it, once all of these are true:

1. The SEARCH prompt was on screen and you used your interact key.
2. You kept aiming at the chest for the first second.
3. The prompt stayed gone for the full 3 seconds.

If the prompt comes back while you are still aiming at the same spot, or you look away during that first second, the search is cancelled. There is one exception, so a fast run of chests isn't missed: if the prompt comes back only after your view has turned somewhere new, and you had kept your aim for that first second, you finished and moved on, so that chest counts straight away.

Counted one by mistake? Press **F10** while Fortnite is focused, or select **Remove last chest**. You can choose a different keyboard key in **Setup**; the app asks first if you pick one you also type with, because chat in Fortnite would then remove chests. Removing a chest when your count is already 0 does nothing, and nothing is sent to Discord.

To pause, press **F9** while Fortnite is focused or use **Pause tracking** in the window or tray. Nothing is counted while paused, and a search under way when you pause is dropped. Pausing also forgets presses made while paused. Undo, pause and interact must be three different keys. To hear the chime, turn it on under **Chime** in Setup and use **Play sound** to check the volume. Players can't add chests by hand, but someone with Manage Server can use `/add` in Discord.

### Matches

The tracker counts chests per match as well as in total. **This match** appears on the Tracker page and, if you leave **Also show this match's chest count** on in Setup, on the in-game overlay. When a match ends, the app saves its count and starts the next one at zero. Your all-time, today and Discord totals are not affected.

A saved replay closes the live count for that match. The results screen can also close the live count before the replay finishes. If you use screen counting only and the tracker misses the results screen, press **F8** in Fortnite or select **Finish match**. F8 can be changed in Setup.

The Tracker page shows the average, median and best chests per match. Matches with no chests are never saved, so they don't pull the average down. **Export history** saves the matches as a CSV file for a spreadsheet. A match still open when the app starts is carried on if it began within two hours, and closed otherwise.

### Replay counting

The tracker reads the recording player's searched and broken chests with the bundled `chest-scan` reader. It uses the recorded chest and player data regardless of the weapon used. When a break has no recorded player, the reader can infer it from the chest's own loot and a single nearby player. Ambiguous breaks are left unassigned.

Chest Tracker watches the replay folder in the background. It reads each new replay as soon as Fortnite finishes saving it, including matches with zero live openings and matches where you left the results screen. A late replay updates its own match and keeps live openings from the next match. The Tracker shows replay status and the latest match breakdown. If a replay is unavailable, any live openings still count. Setup shows the folder being watched.

Fortnite occasionally omits events from a replay, especially during fast vehicle runs. The Tracker warns when loot along a drive suggests vehicle breaks are missing. It needs a recorded break to credit the chest automatically.

**Count my past replays** (in **Edit total...**) reads the replays Fortnite still has and fills in your history from the start of the season (editable). Counts from before the replays are kept, and matches covered by a replay get the replay's count.

### Share card

<p align="center">
  <img src="docs/images/card.png" alt="A share card showing 124 chests over the last 7 days, with match stats and a chart of chests per day, using sample data" width="70%">
</p>

**Report > Share card...** makes the picture above for the period you choose. **Post to Discord** sends it to your match channel (or your chest channel if there isn't one) using your webhook; or copy it and paste it anywhere.

### Chest map

The **Map** tab shows where you stood each time you searched a chest, taken from your replays, as glowing spots (brighter means more chests) over a kilometre grid, or over a picture of the island. Choose all matches, this season, this week, your last match or any single recent match. A **Most searched** line under the controls lists the towns where you searched the most chests. Replays record positions but not the island's picture, so by default the map is a plain grid. Click **Map picture...** and choose a picture of the island (the app keeps a copy). The app lines the dots up by itself for a picture of the whole island like the ones on Fortnite.GG or other map sites; for any other picture, **drag** the dots to move them and **scroll** to resize them until they line up with the picture, using **Turn** and **Mirror** if they come out the wrong way round. For fine adjustment, hold Shift while scrolling, use the arrow keys (click the map first), the **-** and **+** buttons, or type the width in kilometres. Your alignment is remembered; **Save as this picture's default** makes **Reset position** return to it. When a new season changes the island, choose a new picture and line it up again. No map picture is included with the app. Only matches counted from a replay have positions, so after updating run **Count my past replays** once to fill in older ones.

**Colours.** **Colour by** switches the dots from a heat glow to one colour per chest type (chest, rare, buried, sprite) or to opened against broken. Matches counted before v2.2.0 don't record types, so run **Count my past replays** again to fill them in; those dots show in grey until then.

**Group map.** **Show > Group** draws everyone's shared chest positions together, for all matches, this season or this week. Positions are only sent by people who tick **Share my chest positions with the group** (it needs your webhook and player name, and sends the positions of this season's matches when you turn it on, then each new replay-counted match). A shared position is rounded to about 5 metres, comes with the match's start time, and is posted in the same channel as your chest totals. Untick it to stop sending; positions already posted stay in the channel.

<p align="center">
  <img src="docs/images/map.png" alt="The chest map with glowing spots where chests were searched, using sample data" width="70%">
</p>

### Chest map overlay

An experimental extra that puts your chest positions on Fortnite's own full map. In **Settings**, tick **Allow the chest map overlay** (it is off by default) and pick a show / hide key (default **F7**). In a match, open the full map and press the key: dots appear over every chest you've searched this far (all matches). Press it again, or close the map, and they go.

It works by looking at the screen: it checks the map screen is open, then matches the island to a bundled picture of it to work out where the island is on the screen. So the dots follow you as you pan, and they work at any screen size. If you zoom in so far that the island can't be recognised, the dots hide until you zoom out again. Dots are coloured by chest type if the Map tab's **Colour by** is set to that. Like the count badge, the dots can't be clicked and are kept out of the app's screen reads. Fortnite must be in **Windowed Fullscreen** (or windowed) for anything to draw over it; true Fullscreen hides every overlay.

It was set up and checked against screenshots of the Crossbones Isle map. A new season that redraws the island will stop it from recognising the map until the bundled picture (`assets/map_reference.png`) is updated.

### Console counter

Consoles can't run the app, but a phone browser can. `console/index.html` is a free, single-page counter: tap **+1 chest** for each chest, and it posts your total to your group's Discord webhook in the same format as the app, so the leaderboards count it. Enter the same player name you use in the app and the webhook URL from your group's owner; both stay only in that browser. To host it free, turn on GitHub Pages for your repository (**Settings > Pages > Source: GitHub Actions**); the included workflow publishes the page at `https://<your-account>.github.io/chest-tracker/`. Then bookmark it on your phone, or use your browser's Add to Home Screen to install it like an app. Tap **+1 chest** (or **+1 broken chest**) for each chest; when the match ends, tap **End match** and it sends the match's chests, opened and broken counts so the match leaderboards include you. It doesn't send treasures or chest positions.

### Treasures

The **Treasures** tab covers the Treasure Hunters hunt: the week's prizes (choose any week that has started), your chances, Treasure Hours, and your latest finds. Prizes found in a replay are ticked for you; tick any others by hand. If a treasure is found in a replay, a line goes to your match channel in Discord (you can turn this off in Settings), and during the hunt the overlay can show a Treasure Hour countdown.

### Leaderboards

When your app is set up with a player name and webhook, each finished match sends a short stats line (the match's time, chests, how many were opened and broken, and treasures found) to the same channel as your chest counts. The bot reads these to build the **Leaderboards** tab, which only the person running the bot sees, and the `/leaderboard` command. **Share my match history** sends your matches from this season once. Weekly boards start on Monday; the season starts on the date in **Count my past replays**. **Fortnite stats on the boards** are opt-in: each player ticks **Share my stats with the group** in their own Fortnite Stats tab (they need their own Fortnite-API key and player name), and their app sends their overall lifetime and current-season numbers every few hours while it's open. Those categories cover this season (Fortnite's own season) and all time, not "this week". K/D and win rate need 10 matches to rank. Match stats need everyone's app to be version 1.9.0 or newer, and the bot to be the new version too.

### Settings, backups and messages

The **Settings** tab holds the 12 or 24 hour clock, minimize to tray, start with Windows (starts minimized), the overlay options, replay folder, and backups. Backups hold your total, match history, list of changes and ticked treasures; Discord settings are never included. The app can also show a short plain-text message from the developer (for example "a Fortnite update broke replay reading"), which you can dismiss or turn off in **Settings**. Those messages come from [`notices.json`](NOTICES.md) in this repository.

### Updates

In **Setup**, under **Updates**, choose what the app does about new versions:
- **Tell me when there's a new version** (the default): a banner appears with **What's new** and **Install and restart**.
- **Install new versions automatically**: installs when no match with chests is open and Fortnite isn't the active window, then restarts.
- **Don't check for updates**: nothing is checked.

**Check for updates** checks the latest release of this project (`benbryan-ai/chest-tracker`). A download is installed after it matches GitHub's checksum, and the old version is put back if the install fails. For a newer manual build, use [Windows builds](../../actions/workflows/release.yml). If you run the app from source, the update button opens the releases page.

### Known limits

The app can't see inside the game, so these rules are strong evidence rather than proof.

- Holding your aim past the first second and then cancelling could still count.
- A search that finishes makes the prompt vanish about a second after you press, so it counts right away, even if you turn or walk off at once. Searches that end any other way still use the slower confirm rule, which can miss a chest if you turn back to it within 3 seconds.
- Ammo and fruit boxes are skipped by their colors, learned from example screenshots. It only skips when it is fairly sure, so an odd-looking box can still count (use undo), and a brand-new chest skin could in theory be skipped. The log says how chest-like each object looked.
- Anyone with the webhook URL could post to the channel directly, so only share it with people you trust.
- Controllers: only Xbox-style pads (or ones that present themselves as Xbox pads) work, and only for the interact button. The undo key is still a keyboard key. PlayStation pads need Steam Input or DS4Windows to look like an Xbox pad.

## Set up the Discord bot

Only one person in your group needs to do this. Everyone else only needs the shared webhook URL.

| Discord command | What it does |
| --- | --- |
| `/chests` | Everyone's total and today's count. Add a player name to see just theirs. |
| `/leaderboard` | Top 10 players. Choose a period (this week, this season, all time) and a category (most chests, best match, average, opened, broken, treasures, matches). Defaults to this week, most chests |
| `/add` | Corrects a player's count (Manage Server only) |
| `/reset` | Sets a player's count to 0 (Manage Server only) |

1. Go to the [Discord Developer Portal](https://discord.com/developers/applications), select **New Application**, then open **Bot**.
2. Select **Reset Token** and copy the token. Keep it secret, because anyone who has it controls your bot.
3. On the same page, turn on **Message Content Intent**.
4. Under **OAuth2 > URL Generator**, tick the scopes `bot` and `applications.commands`, and the permissions **View Channels**, **Read Message History** and **Send Messages**. Open the generated link and add the bot to your server.
5. Create a channel just for this, such as `#chest-log`, and make sure the bot can see it.
6. In Discord, turn on **User Settings > Advanced > Developer Mode**, then right-click the channel and select **Copy Channel ID**.
7. In the app's **Leaderboards** tab, select **Show bot connection**, paste the token and channel ID, and select **Start bot**.

### Match reports and group game reports

Optional, and separate from the chest log above. Match reports go to a second webhook, so they can go to a different channel.

1. Create a second channel, such as `#match-reports`, and add a webhook to it (Edit Channel, Integrations, Webhooks). Everyone who wants to post matches pastes that URL under **Match reports** in Setup, next to the first webhook. You also need a player name, as for the chest log.
2. When a match ends, the app posts one line, for example `14 chests this match`. Tick off **Post each match to Discord** if you'd rather not share your matches, for example when you play solo. Your match history stays on your PC either way.
3. For a **group game report**, everyone in the squad enters the same **party code** in Setup (3 to 12 letters or numbers, such as `SQUAD42`). The line then carries the code.
4. The person running the bot pastes the match channel's ID into **Match reports channel ID** on the Leaderboards tab, and the bot needs **View Channels** and **Send Messages** there. If it's a different channel than the first, make sure the bot can see both.
5. After the first player's line arrives, the bot waits 3 minutes for the rest of the team (or until 4 players have reported), then posts one report with each player's chests, the team total and who opened the most. It needs at least 2 players. The report is only built while the bot is running, and a report that is pending when the bot stops isn't posted.

A player who opened no chests that match has no line, so they aren't in the report.

## Privacy and anti-cheat

**What the app does:** it takes screenshots while Fortnite is the active window and reads which keys and scroll input you use. It doesn't touch Fortnite's memory, and it doesn't press anything for you. After a match it only reads (never changes) the replay file Fortnite saved, on your PC, using the bundled `chest-scan` program.

**What it sends:** The app asks GitHub for the latest release, for developer messages, and for the treasure hunt data now and then (it downloads these; nothing about you is sent). Update checks can be turned off. Discord is optional; if configured, the app sends your player name and chest count to your webhook, and, if you set the match reports webhook, your chests per match, party code and any treasures found, and, only if you turn on **Share my stats with the group**, your overall Fortnite wins, eliminations, matches, K/D and time played (never your API key). Only if you turn on **Share my chest positions with the group** on the Map tab, it also sends where you searched chests in each replay-counted match (rounded to about 5 metres, with the match's start time) to your chest channel. If you use Fortnite Stats, the app sends the player name and Fortnite-API key to Fortnite-API.com over HTTPS when you select **Refresh stats**. The key and most recent result are stored in the local settings file; the key is not sent to Discord. Screenshots stay in memory and are thrown away (the map overlay also looks at the screen while the full map is open, and keeps nothing). The only image saved for detection is the small prompt picture you select, on your own PC.

**Where your data lives:** your settings, API key, webhook URL and bot token are in `%APPDATA%\ChestTracker`, not in the `.exe`.

> [!WARNING]
> This is much lower risk than anything that modifies the game, but nobody can promise it's allowed under Epic's rules. Use it at your own risk.

## Troubleshooting

**Chests aren't being counted.** Open **Setup > Chest prompt** and watch **Live match** while you look at a chest in Fortnite.

- **The bar stays below the marker:** set up the prompt again. You can save several, such as one in a dark area. Remove old ones after changing resolution or HUD scale.
- **The status says "Can't see the game":** use Windowed Fullscreen, and try turning HDR off.
- **The bar passes but nothing counts:** check that **Interact key** matches your Fortnite binding.
- **Controller button isn't picked up:** in **Setup**, select the interact key box and press the button on the controller. It should appear as, for example, "Controller A button". Use the button you have bound to interact in Fortnite. If nothing happens, check that Windows sees the controller (Settings, Bluetooth & devices).

**Real chests show "Search cancelled".** Keep aiming at the chest for a second after searching.

**It counts when no prompt is showing.** Drag the **Live match** marker up to about 0.85 or 0.9.

**The Discord post fails.** Discord refuses player names that contain "discord" or "clyde", so Setup won't save one. If the app says Discord rejected your name, pick another in **Setup > Your name**. Your chests stay saved and are sent once it's fixed.

**Something else is wrong.** Check the log at `%APPDATA%\ChestTracker\chest-tracker.log`. It's useful to include in a bug report, and it doesn't contain your token or webhook URL.

### Help improve the box filter

Each attempt is logged, for example:

```
Attempt opened: 1.2s after pressing, key used for 0.1s, prompt gone 0.4s, lowest aim match 0.93, final match 0.95, prompt vanished 0.78s after pressing (steady view: True)
Object looked 91% like a chest
```

If a box was counted, or a chest was skipped ("Not counted: looks like an ammo or fruit box"), send those log lines and a screenshot taken while the SEARCH prompt shows. To add examples yourself, put screenshots in `examples/chest/` and `examples/box/` and run `python tools/train_box_filter.py examples --keep`.

## Build from source

You need Windows and Python 3.12. To build the replay reader as well you need the [.NET 10 SDK](https://dotnet.microsoft.com/download); without it the app still builds, but without replay counting (the release build requires it).

```bash
python -m venv .venv-app
```

```bash
.venv-app\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Run the app:

```bash
.venv-app\Scripts\python.exe app.py
```

Run the tests:

```bash
.venv-app\Scripts\python.exe -m pytest
```

Build `Chest-Tracker.exe`:

```bash
powershell -ExecutionPolicy Bypass -File build.ps1
```

The code is in the `chest_tracker` folder, grouped by purpose:

| Folder | What it holds |
| --- | --- |
| `chest_tracker/counting/` | Counting chests: `detection.py` (the rules that decide whether a search counts), `watcher.py` (screen capture, input checks, sending to Discord), `boxfilter.py` (skips ammo and fruit boxes by color), `recap.py` (the end-of-match screen check), `wheel.py` and `gamepad.py` (scroll wheel and Xbox-style controller input), `replays.py` and `backfill.py` (reading finished replays with the bundled `chest-scan` program, and counting past ones), `chime.py` (the optional sound, generated in code) |
| `chest_tracker/data/` | What the app saves: `settings.py`, `matches.py` (chests per match and the history), `adjustments.py` (the editable list of total changes), `marks.py` and `treasures.py` and `content.py` (the treasure hunt data, chances, finds and hand-ticked prizes), `backup.py`, `importer.py` (from other trackers), `notices.py` (developer messages), `timefmt.py` |
| `chest_tracker/stats/` | Numbers built from the data: `goals.py`, `boards.py` (leaderboard periods and categories), `report.py`, `heatmap.py` (the chest map), `ingame.py` (finding Fortnite's map on screen for the overlay), `sharecard.py` (the share card's data), `fortnite_stats.py` (the optional Fortnite-API lookup) |
| `chest_tracker/group/` | The Discord side: `bot.py`, `store.py` (the bot's database), `protocol.py` (the rules for names, webhook links and messages), `reports.py` (the group game report) |
| `chest_tracker/gui/` | The windows: `ui.py`, `widgets.py`, `overlay.py` (the in-game count badge and the map dots), `sharecard_render.py` (drawing the share card) |
| `chest_tracker/system/` | `updater.py` (checks GitHub for new releases and installs them), `version.py` (the version number), `startup.py` (starting with Windows), `paths.py` (where bundled files live) |
| `chest_tracker/app.py`, `app.py` | Starts the app (`app.py` in the main folder just calls it) |
| `assets/`, `console/`, `scanner/`, `docs/` | Bundled images and data, the console counter page, the replay reader (.NET), and the README pictures |
| `tools/` | `train_box_filter.py` retrains the box filter from screenshots, `make_screenshots.py` draws the README pictures from sample data (`python tools/make_screenshots.py docs/images`), `make_icon.py` draws the icon |
| `tests/` | The automated tests. They run on any OS, since the Windows calls are stubbed |

To publish a release:
1. Change `VERSION` in `chest_tracker/system/version.py` (for example to `1.2.0`).
2. Add a `## v1.2.0` section at the top of `RELEASE_NOTES.md` (below its intro) listing what changed. This becomes the release text and the app's "What's new".
3. Commit and push, then tag it: `git tag v1.2.0` and `git push origin v1.2.0`.

The **Release** workflow checks the tag matches `chest_tracker/system/version.py` and that the notes section exists, runs the tests, builds `Chest-Tracker.exe` and attaches it to a GitHub release, which is what the download link and the in-app updater serve.

To test only the replay reader, tag `scanner-v0.0.1` (any `scanner-v*` tag) and the **Scanner** workflow builds `chest-scan.exe` for you.

## Credits and license

[MIT](LICENSE). Chest Tracker began from [Xxoris190/chest-tracker](https://github.com/Xxoris190/chest-tracker), whose copyright notice is kept in the license.

The background replay pickup, the opened and broken breakdown, the replay-first Tracker and Setup pages, and the release workflow improvements come from [masonoschomaeker-ops/chest-tracker](https://github.com/masonoschomaeker-ops/chest-tracker), a fork of this project (MIT, same license). Thank you.

The replay reader (`scanner/`) is built on [LED-N's ChestCounter](https://github.com/LED-N/Fortnite-ChestCounter) and a patched FortniteReplayDecompressor, both MIT; see `scanner/THIRD_PARTY_NOTICES.md`. The treasure hunt data comes from ChestCounter's content file.

Chest Tracker is an unofficial fan project. It isn't affiliated with, endorsed by, or sponsored by Epic Games. Fortnite is a trademark of Epic Games, Inc.
