# Reviewed workflow dependencies

All direct `uses:` references in this repository are pinned to full commit SHAs
listed in `actions-lock.json`. The readable version comments are informational;
the SHA is the dependency that GitHub executes. The lock records the upstream
metadata URL and reviewed action runtime. Application Node.js remains 24 and
Python remains 3.11.

The selected JavaScript actions declare `node24`. Trivy and Codecov are composite
actions; review their nested actions too when changing their revisions. A
composite declaration alone does not establish the runtime of its children.
The current revision's direct and nested action metadata was checked against
upstream before the change. This is not an assertion that future upstream
revisions are safe or compatible.

Use a current GitHub-hosted runner. Node 24 actions require runner 2.327.1 or
newer; checkout's authenticated Git operations from container actions require
2.329.0 or newer, which is the documented minimum for these workflows. This
repository currently uses GitHub-hosted Ubuntu runners, not a self-hosted
deployment runner. Never enable an unsafe checkout or an old Node runtime to
silence a compatibility warning.

To update an action:

1. Review its official release notes and action metadata, including nested
   actions, supported inputs, runner requirements and token/cache changes.
2. Resolve the reviewed release to its full commit SHA. Update the lock and all
   corresponding workflow references together. Use the metadata URL at that SHA.
3. Run `python scripts/check_workflow_actions.py` and
   `python -m unittest discover -s scripts/tests -v` after installing
   `scripts/requirements-release.txt`. The offline check rejects mutable,
   unapproved, mismatched and unused action entries; it does not fetch upstream
   metadata or independently authenticate a maintainer's lock-file assertions.
4. Require the complete exact-commit CI before integration. Keep the aggregate
   release gate, provider audits, SARIF categories and fork guards, artifact
   provenance and deployment confirmations. Do not broaden token permissions.

CI uploads and downloads its two rendered example plans and compares their
bytes. This exercises the current artifact actions without applying a manifest.
Download by name retains direct extraction into the requested directory.
The manual deployment workflow still defaults to `apply: false` and requires
its existing environment, migration and confirmation checks before applying.
Updating these actions does not execute a deployment or certify the Kubernetes
cluster, registry, domain or production capacity.

Official compatibility notes:

- https://github.com/actions/checkout/tree/v6.1.0
- https://github.com/actions/setup-node/tree/v6.5.0
- https://github.com/actions/setup-python/tree/v6.3.0
- https://github.com/actions/upload-artifact/tree/v6
- https://github.com/actions/download-artifact/tree/v7
- https://github.com/github/codeql-action/releases/tag/v4.39.5
- https://github.com/docker/build-push-action/releases/tag/v7.0.0
- https://github.com/docker/setup-qemu-action/releases/tag/v4.0.0
- https://github.com/Azure/setup-kubectl/releases/tag/v5.0.0
- https://github.com/codecov/codecov-action/releases/tag/v7.0.0
