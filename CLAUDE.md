# Notes for Claude

Read `MAINTAINING.md` first: it has the layout, the commands, and what to change for each kind of update.

- `data/` is generated; edit `sources/` or `scripts/` instead, then run `python3 scripts/refresh.py --check`.
- Python: standard library only for `scripts/`, and a side comment on every line (what it does, where each function comes from).
- Never impersonate a browser when downloading. Use only primary, reputable sources and name them in the Sources dialog.
- After changing the app, run `python3 tests/run.py` and raise `CACHE` in `sw.js`.
- Text for the reader: plain sentences, no em dashes.
