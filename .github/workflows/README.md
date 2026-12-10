# GitHub Actions Workflows

This directory contains the CI/CD workflows for building and publishing the Antigravity snap.

## snap.yml

Unified workflow for building, testing, and publishing the snap package to the `latest/stable` channel.

### Architecture Overview

- **Pull Requests**: Runs matrix build and smoke tests across `amd64` and `arm64`. No store publishing.
- **Pushes / Manual Dispatch on `main`**: Runs matrix build and smoke tests across both architectures, then publishes verified artifacts to `latest/stable` via the `latest/stable` environment in `publish` and creates the GitHub Release.

### Runners

- `amd64` builds run on `ubuntu-26.04`
- `arm64` builds run on `ubuntu-26.04-arm`
- Publishing and detection jobs run on `ubuntu-26.04` (or `ubuntu-24.04`)

### Trigger Rules

| Trigger | Job Executed | Target Channel | Description |
|---|---|---|---|
| `pull_request` | `build` | N/A | PR validation and smoke testing across `amd64` and `arm64`. No store publishing. |
| `push` to `main` / `workflow_dispatch` on `main` | `build` &rarr; `publish` &rarr; `release` | `latest/stable` | Matrix build & smoke test across architectures, publishes to `latest/stable` via `snapcraft upload`, and creates GitHub tag and release. |
| `workflow_dispatch` (non-`main`) | `build` | N/A | Manual trigger to build and test the selected ref. |

### Build Job

For each architecture (`amd64`, `arm64`), the workflow:

1. Checks out the repository.
2. Builds the snap with `canonical/craft-actions/snapcraft/pack`.
3. Installs the produced classic-confinement snap with `--dangerous --classic`.
4. Runs a smoke test:
   - Verifies the packaged binary exists: `$SNAP/opt/antigravity/antigravity`.
   - Verifies the AppArmor onexec transition patch is present in `$SNAP/opt/antigravity/resources/app.asar`.
5. Removes the test installation (cleanup always runs).
6. Uploads the built `.snap` as a workflow artifact when on `main`.

### Publish to Stable (`publish`)

When a commit lands on `main`:

1. Waits until **both** `amd64` and `arm64` builds and smoke tests pass.
2. Runs within the `latest/stable` GitHub environment.
3. Downloads the artifacts produced by the `build` job.
4. Sets up Snapcraft with `canonical/craft-actions/snapcraft/setup` and publishes both architectures to `latest/stable` using `snapcraft upload`.

### Create Release (`release`)

Following successful publication to `latest/stable`:

1. Checks out the repository.
2. Extracts `version` from `snap/snapcraft.yaml` to derive tag `v<version>`.
3. Creates the GitHub tag and Release using `gh release create --generate-notes` pointing to the commit on `main`. GitHub automatically detects the previous release tag to generate the changelog.


### GitHub Secrets

**Required:**

- `STORE_LOGIN`: Scoped strictly to the `latest/stable` channel. Export using:
  ```bash
  snapcraft export-login --snaps=antigravity --channels=latest/stable \
    --acls=package_access,package_push,package_update,package_release -
  ```

Used exclusively during the `publish` job. PR builds and matrix compilation runners have zero access to this secret.

### Action Versions

All actions are pinned to immutable commit SHAs:

- `actions/checkout@df4cb1c069e1874edd31b4311f1884172cec0e10` (`v6.0.3`)
- `actions/upload-artifact@043fb46d1a93c77aae656e7c1c64a875d1fc6a0a` (`v7.0.1`)
- `actions/download-artifact@3e5f45b2cfb9172054b4087a40e8e0b5a5461e7c` (`v8.0.1`)
- `canonical/craft-actions/snapcraft/pack@e7516b4ca506445c62f75062dc688cc54640e6b4` (`v1.1.1`)
- `canonical/craft-actions/snapcraft/setup@e7516b4ca506445c62f75062dc688cc54640e6b4` (`v1.1.1`)
- `canonical/has-signed-canonical-cla@19bae73390fdbfdc1ef9a9bb9408d87a1de755f6` (`v2`)

Updates should be reviewed before bumping SHAs.

## cla.yml

Verifies that pull request contributors have signed the Canonical Contributor License Agreement (CLA).

### Triggers

Runs on `pull_request_target` events for:
- `opened`
- `synchronize`
- `reopened`

### Behavior

1. Checks the pull request author against the Canonical CLA records.
2. Exempts bot accounts defined in `bot-accounts` (`dependabot[bot]`).
3. Reports compliance status back to GitHub.

## detect-new-release.yml

Daily monitor for **Antigravity Linux** releases that commits version updates to `main`, automatically triggering `snap.yml` to build, publish to `latest/stable`, and create the GitHub Release.

### Schedule

- Runs once per day on a cron schedule.
- Can also be triggered manually with `workflow_dispatch`.

### Behavior

1. Checks out the repository at branch `main` using `secrets.DEPLOY_KEY`.
2. Runs `scripts/detect_new_release.py` to fetch `https://antigravity.google/download`, extract the latest Linux `x64` and `arm` tarball URLs, and compute their SHA-256 digests when a new release is detected.
3. Commits the updated `snap/snapcraft.yaml` (`version`, `linux-x64` URL & `SHA256`, `linux-arm` URL & `SHA256`) and pushes directly to `main`, which triggers `snap.yml`.

### GitHub Secrets and Permissions

- `DEPLOY_KEY` (`latest/stable` environment secret): Repository SSH Deploy Key with write access (added to the `main` Ruleset Bypass list so `main` stays protected for human PRs).
- Workflow permissions: `contents: read` (write access to `main` is provided over SSH via `DEPLOY_KEY`).
