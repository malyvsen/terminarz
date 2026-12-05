# terminarz

Mirrors two student timetables into Google Calendar on one shared account:

- `UAFM` — the authenticated personal timetable.
- `CMUJ` — the department schedules for one study group.

`.state/` (gitignored) holds secrets and `providers.yml`, created by `task init`.

No timetable images are produced. The tool only writes events it owns and
previews changes with `--dry-run`.
