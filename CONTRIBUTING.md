# Contributing

## Commit messages

This repo uses [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<optional scope>): <short imperative summary>

<optional body: what changed and why>
```

Types:

| Type | Use for |
| --- | --- |
| `init` | the very first commit |
| `feat` | a new feature or user-visible capability |
| `fix` | a bug fix |
| `style` | look and layout (no behaviour change) |
| `perf` | speed or smoothness improvements |
| `refactor` | code changes that don't change behaviour |
| `docs` | README, guides, comments |
| `test` | adding or changing tests |
| `build` | build, packaging and tooling |
| `ci` | GitHub workflows and repository automation (`.github/workflows/`, `dependabot.yml`) |
| `chore` | everything else (version bumps, housekeeping) |

Scopes in use: `whitelist`, `build`, `ci`, `release`, `readme`.
Keep the subject lowercase, under ~72 characters, without a trailing full stop.
Write in British English (behaviour, colour, licence) and dates as 1 December 2026.

## Pull requests

Open a pull request against `master` and fill in the template: summary, changed files, why, impact and testing.
Tick only the checks you actually ran.

Pull requests are squash-merged, so the title becomes the commit message and the line in the release notes: write it as
a Conventional Commit too. Keep a bug fix in its own `fix:` pull request, so the notes list it under Fixes.

## Before committing

Run the same checks as CI:

```bash
python -m json.tool sources.json > /dev/null
python -m unittest discover -s tests -v
ruff check build.py tests
shellcheck *.sh
```

## Releases

Releases are made by `.github/workflows/update.yml` every day, and on each push to `master` that changes
`sources.json`, `whitelist.txt` or `build.py`. It rebuilds the lists and publishes a versioned release with SHA-256
checksums.
