<p align="center"><img src="diamante/assets/diamante.png" width="72" alt=""></p>

<h1 align="center">Contributing to Diamante</h1>

<p align="center"><em>Rules, workflow and releases</em></p>

<p align="center"><b>English</b> · <a href="CONTRIBUTING.it.md">Italiano</a></p>

<p align="center">
  <a href="README.md">Home</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="docs/REAL_SERVER_CHECKS.md">Real server checks</a> ·
  <a href="docs/SOURCES.md">Official sources</a> ·
  <a href="SECURITY.md">Security</a> ·
  <b>Contributing</b>
</p>

---

Thanks for helping! Please read these rules first: they keep the project safe to share.

## Ground rules

- **Nothing environment-specific in the code**: no real hostnames, domains, ports, paths,
  usernames or organisation names. Everything comes from profiles or user input.
- **No secrets on disk** and **no secrets in logs**: passwords go to the OS keyring through
  `diamante.core.secrets`; everything logged or shown passes through `diamante.core.redact`.
- **Read-only by default**: any action that changes server state needs the profile's write mode,
  a confirmation showing exactly what changes, a dry-run option and an audit-log entry.
- **No PowerShell, no code generated or compiled at runtime, no subprocess tricks.**
- All SOAP calls go through `diamante.core.soap.SoapClient`.
- Before implementing a SOAP request, read its page in the official API reference and add a
  test with a mocked response. Do not invent attributes. Add the request, with its link, to
  [docs/SOURCES.md](docs/SOURCES.md) and [docs/SOURCES.it.md](docs/SOURCES.it.md) (a test
  checks it).
- Test fixtures use `example.org` / `mail.example.org` only. Never commit real data, exports
  or screenshots with real data.
- Do not use Zextras/Carbonio logos, colours or UI screenshots as branding.

## Workflow

1. Create a virtual environment and `pip install -e .[dev]`.
2. Make small, reviewable changes.
3. Run `ruff check .`, `ruff format --check .` and `pytest`; all must pass.
4. Update `CHANGELOG.md` and `CHANGELOG.it.md` (and both READMEs when behaviour changes; `python tools/screenshots.py`
   renders their screenshots again when the interface changes).
5. Code, comments, docstrings and commit messages in English; UI text goes in
   `diamante/locales/it.json` **and** `en.json` (a test checks both have the same keys).
6. README, guides and release notes exist in English and Italian (`NAME.md` and
   `NAME.it.md`): change them together (a test compares their structure).

## Releasing

1. Bump `__version__` in `diamante/__init__.py` and move the `Unreleased` notes of
   `CHANGELOG.md` and `CHANGELOG.it.md` under the new version. The release description is
   made of both (`tools/release_notes.py`), with the same sections and number of items.
2. Optionally build locally: `pip install -e .[build]` then `python tools/build.py`.
3. Commit, then tag and push: `git tag v<version>` and `git push origin v<version>`.
   The Release workflow refuses a tag that differs from `__version__`, runs the tests on
   Windows, Linux and macOS, builds and smoke-tests the packages of each (Windows
   executables, Linux AppImage, macOS app bundle zip) and publishes them with one
   `SHA256SUMS.txt`. "Run workflow" on the Release workflow makes a trial build of all
   three without publishing anything (files kept as workflow artifacts).

## Adding a feature module

Create `diamante/modules/<name>/`, register a `ModuleInfo` (title key, required rights,
whether it writes, GUI factory, CLI sub-app) and add tests. See `docs/ROADMAP.md`.
