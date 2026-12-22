# Verify a release

Start in a clean checkout with Python 3.11 or newer. Keep all environments, test material and artifacts outside the source tree. The portable check reads the inventory before loading the engines.

```sh
python -B verify.py
```

This checks source digests, syntax, JSON, local links, all 57 commands, 62 example runs, the unit suite and 228 legacy behavior checks. A checksum records byte identity. Confirm the origin separately. To exercise the installed wheel and the MCP adapter, use a fresh virtual environment and the same commands as [continuous integration](../.github/workflows/check.yml).

## Maintainers

1. Review all staged public files. Keep data, credentials, local caches and unpublished material out. Stage intended changes, run `python -B scripts/release.py --inventory` and stage the updated SHA256SUMS. Check `git diff --cached --check` and rerun verification.
2. Build the wheel and source distribution with `python -m build --wheel --sdist`. Run `python -m twine check --strict dist/*` in Bash. In PowerShell pass the full wheel and source archive paths explicitly.
3. Create the portable ZIP and release hashes with `python -B scripts/release.py --archive dist` in a fresh output directory. Confirm a fresh extraction passes verification. Check the source distribution builds an equivalent wheel, then test installing the actual wheel with its MCP extra on Windows and Linux.
4. Release only a tested commit, tag it with v followed by its version, and attach the wheel, source, portable ZIP, SHA256SUMS.txt and verification notes. Run the public download checks. Never replace a published version with different bytes.

## Python package index

GitHub Releases is the primary download until PyPI publication has passed. Avoid unqualified package names before checking the publisher.

The project owner must register a PyPI account, verify the email address, enable two-factor authentication and [configure a pending Trusted Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/). Set the project to `cq-advisor`, GitHub owner to `danielhamelberg`, repository to `cq-advisor`, workflow to `release.yml` and environment to `pypi`. This does not reserve the name.

Dispatch [Publish existing release](../.github/workflows/release.yml) on the verified version tag. The job downloads the released files, compares their digests with the pinned verification record in the default branch and sends only the wheel and sdist via OIDC. It never uses a stored PyPI token. Afterward verify index hashes and a clean `uvx cq-advisor@0.32.0 --demo` on both systems before advertising the shorter command. If the name is unavailable, keep GitHub URLs and resolve naming before another release.

For rollback, use an earlier verified release URL and preserve the original observation ledger. Uninstall a persistent user tool with `uv tool uninstall cq-advisor`. Remove only registrations created for CQ Advisor.
