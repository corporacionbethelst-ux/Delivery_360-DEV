"""Read existing provider diagnostics with four real lab roles, never send messages."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from uuid import UUID

if __package__:
    from . import local_read_benchmark as bench
    from .provider_scope_review import review, selected_channels
    from .report_io import write_report
else:
    import local_read_benchmark as bench
    from provider_scope_review import review, selected_channels
    from report_io import write_report

PATH = "/api/v1/notifications/providers/diagnostics"
ROLES = ("SUPERADMIN", "GERENTE", "OPERADOR", "REPARTIDOR")
ERROR = "Local provider inspection rejected; private details omitted."


class ProviderClient(bench.Client):
    def allowed_paths(self):
        return {"/health/ready", "/api/v1/auth/login", "/api/v1/auth/me", PATH}


def run(tool, revision, selection):
    selected = selected_channels(selection)
    if type(revision) is not str or not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError(ERROR)
    image = bench.verify_target(tool)
    clients, identities = {}, set()
    for role in ROLES:
        client = bench.authenticated_client(tool, role, ProviderClient)
        status, body, error = client.request("/api/v1/auth/me")
        identity = body.get("id") if isinstance(body, dict) else None
        if (error or status != 200 or type(identity) is not str
                or str(UUID(identity)) != identity or identity in identities
                or body.get("role") != role):
            raise ValueError(ERROR)
        identities.add(identity)
        clients[role] = client
    before = bench.snapshot(tool, "operational-pages")
    anonymous = ProviderClient(tool.source["api_port"])
    status, _, _ = anonymous.request(PATH)
    if status != 401:
        raise ValueError(ERROR)
    access = {"anonymous": status}
    primary = None
    for role in ROLES:
        status, body, error = clients[role].request(PATH)
        expected = 200 if role in ("SUPERADMIN", "GERENTE") else 403
        if status != expected:
            raise ValueError(ERROR)
        access[role] = status
        if expected == 200:
            if error:
                raise ValueError(ERROR)
            review(body, selected)
            if role == "SUPERADMIN":
                primary = body
    after = bench.snapshot(tool, "operational-pages")
    if before != after or primary is None:
        raise ValueError(ERROR)
    canonical = json.dumps(primary, sort_keys=True, separators=(",", ":")).encode()
    return dict(
        schema=1, scope="local_notification_provider_inspection",
        source_revision=revision, api_image_id=image,
        access_checks=access, distinct_role_identities_verified=True,
        diagnostic_checked_at=primary["checked_at"],
        diagnostics_canonical_sha256="sha256:" + hashlib.sha256(canonical).hexdigest(),
        proposed_scope=review(primary, selected), protected_tables=len(before),
        protected_data_unchanged=True, login_changes_auth_metadata=True,
        external_delivery_verified=False, production_scope_verified=False, changes_readiness=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--channel", action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        selected_channels(args.channel)
        if (not re.fullmatch(r"[a-f0-9]{40}", args.revision)
                or args.output.exists() or args.output.is_symlink()):
            raise ValueError(ERROR)
        tool = bench.recovery.Recovery()
        result = run(tool, args.revision, args.channel)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        write_report(args.output, result)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        parser.exit(1, ERROR + "\n")
    print("Real provider diagnostics inspected; no external activation or delivery.")


if __name__ == "__main__":
    main()
