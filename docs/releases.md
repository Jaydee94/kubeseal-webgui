# Releases and updates

kubeseal-webgui is released automatically. Most releases are small **patch
releases** that ship once a week and mostly carry updated dependencies and
base images. This page explains what to expect, how to find out what changed,
and how to update safely.

## Release cadence

| What | When |
|---|---|
| Release check | Every Sunday morning (UTC), automatically |
| Patch release | Only if there are releasable changes since the last release; otherwise nothing is published that week |
| Minor / major release | Whenever a feature (`feat`) or breaking change has been merged. Also published by the Sunday run, or earlier if a maintainer triggers it by hand |
| Security fix | A fix PR is opened immediately and merged once CI is green; it ships with the next release (Sunday, or earlier if a maintainer triggers the workflow) |

Versions follow [Semantic Versioning](https://semver.org/). Git tags and
image tags are plain version numbers without a `v` prefix, for example
`4.19.2`.

## What is in a weekly patch release?

A patch release is built from everything merged to `master` since the last
release. In practice that is mostly:

- **Dependency updates** for the API (Python) and the UI (npm). Minor and
  patch updates are grouped and merged automatically once all checks pass.
  Freshly published npm and PyPI versions wait three days before they are
  adopted.
- **Base image updates.** Both images are built on hardened
  [Chainguard](https://www.chainguard.dev/) images. Their digests are updated
  automatically because they carry the OS-level CVE fixes.
- **The bundled `kubeseal` CLI**, when a new Sealed Secrets release is out.
- **Bug fixes** (`fix`) and performance improvements (`perf`).

Both images are scanned with [Trivy](https://trivy.dev/) on every pull request
and on every push to `master`, and again every Monday to catch newly published
CVEs. The scan fails on new CRITICAL or HIGH findings. The only exceptions are
documented, time-limited entries for the upstream `kubeseal` binary, which
this project does not recompile.

A patch release does **not** contain new features, new Helm values, or
breaking changes. Those would be a minor or major release and are called out
in the release notes.

## Where to read what changed

Every release is a [GitHub Release](https://github.com/Jaydee94/kubeseal-webgui/releases)
with automatically generated notes, grouped by type:

| Section | What it means for you |
|---|---|
| 🐛 Bug Fixes | Behavior changed. Read these first |
| ✨ Features | New functionality (minor releases) |
| 🚀 Performance Improvements | Faster, no behavior change |
| 📦 Chores | Mostly dependency and base image bumps; the entries `update dependency …` and `update chainguard … images` are the weekly routine |
| 📚 Documentation, ✅ Tests, 🔧 CI/CD, ♻️ Code Refactoring, 👷 Build System | Internal, no effect on a running installation |

A patch release whose notes list only 📦 Chores is a routine maintenance
release. Updating is recommended because it picks up the latest base image
and dependency fixes, but nothing needs your attention.

Anything that requires action on your side (for example a renamed Helm value)
is announced under a `BREAKING CHANGES` heading and only ships in a major
release.

## Versions: chart and application

The Helm chart and the application have separate version numbers:

| | Example | Meaning |
|---|---|---|
| Application version (`appVersion`, image tag) | `4.19.2` | The version shown in the GitHub Release |
| Chart version (`version`) | `6.3.4` | Increases by one patch step with **every** release, including minor and major application releases |

The chart version therefore says nothing about how big a change is. Look at
the application version, or at the GitHub Release, to judge the impact.

Each chart release pins the images of the same application version in its
`values.yaml`, so upgrading the chart upgrades the UI and API images together.

## Updating

Check what is installed and what is available:

```bash
helm list --namespace kubeseal-webgui
helm show chart oci://ghcr.io/jaydee94/kubeseal-webgui/charts/kubeseal-webgui
```

Update to the latest release, keeping your own values:

```bash
helm upgrade kubeseal-webgui \
  oci://ghcr.io/jaydee94/kubeseal-webgui/charts/kubeseal-webgui \
  --namespace kubeseal-webgui \
  --values my-values.yaml
```

Pass the same values file you installed with. Avoid `--reuse-values`: it
ignores defaults added by newer chart versions, which can break a minor or
major upgrade.

To pin a specific release, add `--version <chart version>`. If something goes
wrong, roll back to the previous revision:

```bash
helm history kubeseal-webgui --namespace kubeseal-webgui
helm rollback kubeseal-webgui <revision> --namespace kubeseal-webgui
```

kubeseal-webgui is stateless, so an update or rollback only replaces the pod.
No secrets or sealed-secret data are stored by the application.

### Updating automatically

If you want to follow the weekly releases without manual work, point your
GitOps tool (Argo CD, Flux) at the OCI chart.

Be careful with version ranges. The chart version only ever increases by a
patch step (see above), so a range such as `6.*` or `6.3.*` does **not**
protect you from a new application major or minor release. If you want only
patch releases of the application, review each update (for example via the
pull requests of a tool like Renovate) instead of relying on a range.

Patch releases are low risk but not zero risk: a bumped dependency can still
change behavior. If you have a staging environment, let updates run through it
first.

## Supported versions

Releases are cut from a single branch (`master`), so fixes ship in new
releases and are not backported to older ones. The way to get a fix is to
update to the latest release. See
[SECURITY.md](../SECURITY.md) for supported major versions and how to report
a vulnerability.
