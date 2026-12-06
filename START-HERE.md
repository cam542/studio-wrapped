# Studio Wrapped

Install the skill once, then supply your own studio profile and reports for each build. The skill includes the editable template, calendar, fonts and offline video renderer.

## Export your data

1. Unpack the kit. In your Chromium-based browser's Extensions page, enable developer mode and choose **Load unpacked**. Select the **studio-tracker-export** folder containing manifest.json.
2. Sign in to Challenge Tracker normally. Select your studio, open the extension from that tab and check the studio number it displays. **Check this date** lets you compare one benchmark with the staff report. **Export Wrapped totals** downloads the shared calendar's benchmark results, personal records and final Marathon Month standings. **Export full year** also includes daily Marathon Month reports. Inspect Coverage.json for missing or partial views.
3. Export **Schedule at a Glance** with member-level signed-in rows and **Attendance without Revenue** for the same period and studio from Mindbody. Keep the complete local roster for building the year in review. The optional event-day roster field in the extension is for operators who want the export ZIP itself to contain roster matches.

## Build in a file-enabled workspace

Upload **studio-wrapped-skill.zip** through the workspace's custom-skill uploader if enabled, or unpack the skill in a Python workspace. Supply the Tracker ZIP and the two Mindbody exports separately. Identify the studio name, number, IANA time zone and date range. Each studio can supply its approved logo, fonts and recognition preferences. Class starts and coach names come from the actual schedule.

A first request can be: “Use Studio Wrapped to reconcile these exports. Build the studio lobby preview and one member preview. Show me the report coverage and the source of the member's first class and featured PR.”

For a member, select their Mindbody ID. If they want app statistics included, add their confirmed Activity totals for the same window. A First Visit report supports its recorded cohort. To count everyone new to this location, supply its full prior Attendance Analysis report through the previous day. Console mileage adds station rankings.

## Build in a local Python environment

Unzip **studio-wrapped-skill.zip**, open the studio-wrapped folder and use Python 3.10 or newer. Run the commands with your environment’s Python launcher. Copy studio-profile.example.json to studio-profile.json and fill its five blank fields. Use ISO dates. Optional location labels allow exact matching when Mindbody prints a name without a studio number.

```
python -m pip install -r requirements.txt
python scripts/build.py build --profile studio-profile.json --schedule schedule.xlsx --attendance attendance.xlsx --tracker tracker.zip --out studio-cut
```

Add `--member-id MEMBER_ID` and use a different output folder to produce a vertical member video. The default studio edition is 1920 × 1080 and the member edition is 1080 × 1920, both H.264 at 24 fps. The member edition includes an original instrumental. The lobby loop is silent. Python draws all frames and FFmpeg encodes them. The HTML is a separate optional viewing format. The data-only mode also works in environments with limited media tools. Full commands and optional inputs are in SKILL.md.

Keep the skill as one shared master. Store the member's **Wrapped-data.json** and **Wrapped.mp4** in the member folder. Rerun the render command with that JSON and the same version of the template to regenerate the preview. Keep the studio's custom branding alongside its master when used.
