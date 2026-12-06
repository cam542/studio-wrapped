# Studio Wrapped

Build a landscape year-in-review for a fitness studio or a vertical recap for a member from studio-supplied attendance and benchmark reports.

## For studio managers

Download **studio-wrapped-kit.zip** from [GitHub Releases](https://github.com/cam542/studio-wrapped/releases). It contains the staff-side benchmark exporter, the skill and the setup guide. If you already have the exporter and the reports, download **studio-wrapped-skill.zip**. Follow [the setup guide](START-HERE.md) to make your first preview.

Staff export data from their own signed-in Challenge Tracker session. The Python builder uses the studio's uploaded Mindbody reports, schedule, coach names and local class starts. Keep real reports and member media in your private workspace. Use fictional inputs for public issues and examples.

## For developers

The exporter source is in `studio-tracker-export/`. The portable skill, artwork and video builder are in `studio-wrapped/`. The [skill instructions](studio-wrapped/SKILL.md) include the supported inputs and commands.

To package a tagged version, run `python package_release.py` from this folder. Attach the two ZIPs in `dist/` to the GitHub release. The packager includes only named release files. It checks that both tools use the same benchmark calendar and includes the repository license and third-party notices.

## License

Studio Wrapped is available under the [MIT License](LICENSE). Copyright © 2026 Cameron Lothridge.

The bundled Barlow fonts carry their own licenses. See [third-party notices](THIRD-PARTY-NOTICES.md).
