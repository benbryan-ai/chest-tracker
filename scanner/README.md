# chest-scan

Counts the chests the recording player searched or broke in a completed Fortnite replay. The JSON output includes `Opened`, `Broken`, and `ChestSpots`, `ChestKinds` and `ChestBroken` (what each search was and whether it was broken). An already opened chest contributes one count when it later breaks. Fortnite can omit destruction events, including some vehicle breaks.

    chest-scan [--json] [--timeout SECONDS] [replay or folder]...

With no path it scans `%LOCALAPPDATA%\FortniteGame\Saved\Demos`.
Status per file: `ok`, `live` (still recording), `incomplete` (no key, match didn't finish), `error`.

Credits: see THIRD_PARTY_NOTICES.md.
