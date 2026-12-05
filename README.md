# terminarz

Mirrors two student timetables into Google Calendar on one shared account:

- `UAFM` — the authenticated personal timetable (dziekanat login, PDF export).
- `CMUJ` — the department schedules (rotation matrix plus neurology, interna,
  chirurgia, and okulistyka files) for one study group.

One gitignored `.state/` directory holds everything that must never be
committed: the Google OAuth client and token, downloads, and
`providers.yml`. Copy `providers.example.yml` to `.state/providers.yml`
(`task init` does this when the file is missing) and edit the `uafm` and
`cmuj` sections. The dziekanat login (`username`, `password`,
`totp_secret`) lives in the `uafm:` section of `.state/providers.yml`,
never in the environment.

No timetable images are produced. The tool only writes events it owns and
previews changes with `--dry-run`.
