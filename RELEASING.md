# Releasing a new version

Repository: https://github.com/MSakal767/ha-coin-catalog.

Each version is published as a git tag and a GitHub release. The Marketplace (formerly HACS) reads the releases, so people see the update under **Settings > Updates** and can go back to an earlier version.

1. **Set the version** in `custom_components/coin_catalog/manifest.json`, for example `"version": "0.7.0"`, and the same in `VERSION` in `custom_components/coin_catalog/const.py`. Update the version line in `README.md` to match. An open Coins page compares its own version with `VERSION` and asks to be reloaded when they differ.
   Add the version and what changed at the top of `CHANGELOG.md`.
2. **Run the tests** locally: `pytest`.
3. **Push to GitHub** and wait for both checks to pass: **Validate** (Marketplace) and **Validate with hassfest**.
4. **Tag the commit** with the same number and a `v` in front: `git tag v0.7.0`, then `git push origin v0.7.0`.
5. **Publish a GitHub release** from that tag (Releases > Draft a new release), titled `v0.7.0`, with a short list of what changed.

Keep the tag, the release and the manifest version the same. A release whose tag doesn't match the manifest version shows the wrong version in Home Assistant.

Version numbers: raise the middle number (0.6.0 to 0.7.0) for new features, and the last number (0.6.0 to 0.6.1) for fixes only.

Before the first release, on the repository's GitHub page: add a short description, add topics (for example `home-assistant`, `hacs`, `coins`), and keep Issues turned on. The Marketplace check looks for these.
