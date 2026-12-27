# Contributing

Bug reports, documentation fixes and pull requests are welcome, in English or Chinese. The
[roadmap](docs/ROADMAP.md) lists what is planned and what is not.

**Use fictional data only.** Never put real holdings, account exports, API keys, cookies or private reports in an issue,
a screenshot, a test or a commit. `make tour` and `make demo` give you data to show.

## Set up

You need Python 3.10+, Node.js 22.12+ and Bash 4.3+.

```bash
python3 -m venv .venv && source .venv/bin/activate
make setup
make setup-dev     # pytest and the browser driver
make tour      # fictional data, no API key
```

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) shows where things are, how data flows, and what to touch for a new page,
endpoint or assistant tool. Something only you need can be an [extension](docs/EXTENSIONS.md) instead of a change here.

## Check your change

These are the checks CI runs. Tests use no network and no API key.

```bash
# Python (CI: 3.10, 3.11 and 3.12)
make test                                  # python3 -m pytest -q runs it in one process
(cd dashboard && python3 -c 'import backend.main')

# Node 22
node --test openclaw/feishu-workbench-bridge.test.mjs
node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
(cd dashboard/frontend && npm run build && npm audit --audit-level=high)

# Browser: each starts its own backend and web app on free ports, with fictional data
python3 -m playwright install --with-deps chromium
for smoke in tests/browser_*smoke.py; do python3 "$smoke" || break; done

# After staging your files: looks for private data
python3 scripts/check_public_artifacts.py
```

Python packages are installed in the exact versions of `dashboard/requirements.lock`. After changing
`dashboard/requirements.txt`, run `make lock` (it needs [uv](https://docs.astral.sh/uv/)) and commit both files. A weekly
CI job runs the tests with the newest versions of everything.

CI also builds the Docker images. You need not run everything for a small change: run the tests of the part you touched,
and the browser check of the page you changed. Set `TRACKER_SCREENSHOT_DIR` to keep the screenshots of a browser check.

The last command finds common private files and tokens. It cannot judge pictures or prose, so look at those yourself.

## Pull requests

- One feature or one fix per pull request. Say what was wrong or missing, what changes for the user, and how you
  checked it.
- Add a test that fails without your change. For a figure, give a fictional example: currency, quantity, price, cash
  movement, date and the expected result.
- A change to the backtester that can move a figure needs an example worked out by hand, in
  `dashboard/backtesting/golden_ledgers.json` or a test. If results that people have saved will change, raise
  `ENGINE_VERSION` in `dashboard/backtesting/engine.py` and say in the changelog which results change and why.
- Keep the [rules that hold everywhere](docs/ARCHITECTURE.md#rules-that-hold-everywhere). In short: only a confirmed
  proposal changes the ledger, money is never a float, and an unknown figure is never 0.
- For a larger change, open an issue first.

**Commits** are named `area: what changed`, for example `import: keep the order of rows without a time`.

**Changelog.** A change that users notice gets one or two sentences in the unreleased section at the top of
[CHANGELOG.md](CHANGELOG.md), under Added, Changed, Fixed or Security.

**Text on the pages** is written in Chinese in the code and has its English in a dictionary. On a page, wrap it in `t('…')`
(`tx` for a sentence with elements in it, `tc('where', '…')` for a word that needs another English word there) and add
the English in `dashboard/frontend/src/i18n/en/`. In the backend use `msg('… {name} …', name=…)` and add the English in
`dashboard/core/texts_en.py` (for the backtester in
`dashboard/core/texts_en_backtest/`). Write whole sentences with named values; do not put sentences together from pieces. The
tests name every text without its English. If you know only one of the languages, write both as well as you can and say
so in the pull request.

**Documents in two languages.** These exist in English and Chinese, so change both:
README, the [full guide](docs/FULL_GUIDE.md), CONFIGURATION, LIMITATIONS and RESEARCH. A step on a page is described in
the guide.

## Versions

Versions are `major.minor.patch`.

- **Patch**: fixes only. You can update without reading anything.
- **Minor**: new features. Your data keeps working, and the changelog says what to do when updating.
- **Major**: something you rely on is removed or works differently.

Data is upgraded when the new version first needs it. Going back to an older version is not supported: restore the
backup you made before updating. Only the latest release gets fixes.

## Conduct and security

Please read the [code of conduct](CODE_OF_CONDUCT.md). Report a vulnerability as described in
[SECURITY.md](SECURITY.md#reporting-a-vulnerability), not in a public issue.
