# Hafij's dynamic GitHub profile telemetry

This package adds a daily GitHub Actions job that regenerates both Singularity-style telemetry SVGs for `me-hafij`.

## Files in this package

- `README.md` — your profile README with a non-hardcoded telemetry alt description.
- `scripts/update_telemetry.py` — fetches GitHub data and draws the telemetry SVGs.
- `.github/workflows/update-telemetry.yml` — runs daily at 00:00 India Standard Time and can also be run manually.
- `reference/singularity-telemetry-dark-original.svg` — a copy of the original uploaded sample, kept only as a backup/reference. The generator writes the live file `assets/singularity-telemetry-dark.svg` and its light counterpart.

## Install into the `me-hafij` repository

1. Keep `README.md` at the repository root.
2. Copy `scripts/update_telemetry.py` into `scripts/` in the repository.
3. Copy `.github/workflows/update-telemetry.yml` into `.github/workflows/`.
4. Keep all nine template artwork files in the locations referenced by README. The generator creates the two telemetry files; download and upload the other seven files from README Templates:
   - `assets/singularity-hero-dark.svg`
   - `assets/singularity-hero-light.svg`
   - `assets/singularity-end-dark.svg`
   - `assets/singularity-end-light.svg`
   - `assets/links/email.svg`
   - `assets/links/instagram.svg`
   - `assets/links/linkedin.svg`
5. In GitHub, open **Settings → Actions → General → Workflow permissions** and allow read and write permissions. Save if you change it.
6. Open **Actions → Update GitHub telemetry → Run workflow** to test it. The first run should create/update:
   - `assets/singularity-telemetry-dark.svg`
   - `assets/singularity-telemetry-light.svg`
7. Refresh the profile README. If the workflow fails, open the failed run and inspect the first red step's error.

## Data and limitations

- Contributions come from GitHub's contribution calendar for the rolling last 365 days. The contribution graph follows GitHub's own contribution rules.
- Only contribution activity visible to the workflow is included. Private contribution details may not be available from the repository's built-in `GITHUB_TOKEN`; this package does not ask you to create or paste a personal access token.
- Stars are summed across up to 100 public repositories owned by `me-hafij`; language percentages are based on language bytes reported for those repositories.
- The streak is calculated within the rolling 365-day window.
- The job runs once per day; it is not real-time. GitHub's scheduled jobs can start a little later than the scheduled minute.

## Local test (optional)

From the repository root, set `GITHUB_USERNAME=me-hafij` and run `python scripts/update_telemetry.py`. A GitHub token is optional for public data, but GitHub Actions supplies its built-in token automatically.
