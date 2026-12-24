# TODO

- [ ] Create and publish a Homebrew tap/formula for `raiplaysound-cli` so the
  tool can be installed publicly with `brew install`.

## Propositions

### Static My Shows favourites page and catalog export

- [ ] Add a lightweight static page for browsing RaiPlaySound programs and
  managing the user's favourites, alongside the generated podcast index.
- Description: Publish a second page in the configured podcast output root,
  with a ShowRSS-style program selector and per-program recent-episode view.
  Keep the page static and let JavaScript read CLI-generated JSON catalog and
  episode data plus a human-editable, one-program-per-line favourites file.
  The CLI should read an optional configured favourites-file path in
  preference to `FAVORITES`, preserving the existing config as a fallback.
  Persisting edits from the browser depends on a separate PiServ/PiGuard
  gateway write API; define and integrate against that contract without adding
  a web server to this project or duplicating catalog/episode extraction.
- Actions:
  - [ ] Generate catalog JSON from the existing RaiPlaySound catalog logic and
    publish it beside the static pages in the configured podcast output root.
  - [ ] Support a configurable plain-text favourites file with one programme
    slug or URL per line. Read it for `--favourites` and daily sync when
    configured, and retain `FAVORITES` as the fallback when no file is set.
    Cover parsing, missing or unreadable files, and precedence with tests.
  - [ ] Add a static `My Shows` page that searches and alphabetically lists the
    available programs, adds/removes favourites, and shows the selected
    program's episodes from the last 30 days with official program links and
    episode links when Rai provides them.
  - [ ] Match the existing index's visual style, show program artwork when
    available, and add navigation links between the index and `My Shows`.
  - [ ] Reuse the existing catalog freshness/version checks in the daily
    workflow and export the JSON even when the catalog cache remains fresh;
    do not force a full catalog fetch on every run.
  - [ ] Agree the browser write API contract with the PiServ/PiGuard gateway
    work so page edits persist to the configured favourites file.
  - [ ] Document the page, data files, favourites-file precedence, and
    gateway dependency in the README and changelog when implemented.
