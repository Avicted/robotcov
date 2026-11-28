# Security

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private vulnerability reporting
(*Security* tab, *Report a vulnerability*) on this repository. Reports are handled on a
best-effort basis; there is no bug bounty.

Only the latest release, and the latest commit on `master`, are supported.

## What robotcov does with your files

`robotcov report` parses `.robot` and `.resource` files and reads its own JSON data files; it
runs no code from them and makes no network connections. `robotcov run` starts the command
you give it (Robot, or the `--runner` you name) with a listener that records which lines ran.
Treat data files like any build artifact: a crafted data file can only make a report wrong,
not run anything.

## How the project defends itself

* Everything runs in one Docker image whose base image and tools are pinned by digest.
* `make check` (the pre-push hook, and CI) audits the locked Python dependencies (`pip-audit`)
  and the image (Trivy, fixable HIGH and CRITICAL). `make sbom` writes a CycloneDX SBOM.
* GitHub Actions are pinned by commit SHA, and the repository setting "require actions pinned to
  a full-length commit SHA" enforces it; Dependabot proposes updates weekly.
* gitleaks scans every commit.
* A ruleset stops force pushes to `master` and its deletion. The maintainer can still push to
  it directly, guarded by the pre-push `make check`; contributions come as pull requests, which
  CI checks.
* Private vulnerability reporting is on (see above).
* Accepted findings live in `.trivyignore.yaml`, scoped to one file, with a reason and an
  expiry date after which the audit fails again.

## CI

CI runs only on GitHub-hosted runners (throwaway machines), with `contents: read` and no stored
credentials. There is no self-hosted runner: one executes a pull request's workflow code with its
user's rights, which is not safe for a public repository.

## Known limitations

* The ruleset does not require pull requests or a green CI run for the maintainer's own pushes
  to `master`: only the pre-push hook does.
* The `gitleaks` binary in the image (v8.30.1, the latest release) has known Go standard
  library findings that no release fixes yet. They are accepted until 2027-01-31, as explained
  in `.trivyignore.yaml`.
