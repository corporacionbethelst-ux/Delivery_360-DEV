"""Read existing provider diagnostics with four real lab roles, never send messages."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import time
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
STAGES = {"target", "authentication", "identity", "snapshot", "anonymous_access", "role_access", "diagnostic_schema"}


class InspectionFailure(ValueError):
    def __init__(self, stage):
        self.stage = stage if stage in STAGES else "target"
        super().__init__(ERROR)


def checked(stage, call):
    try:
        return call()
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        raise InspectionFailure(stage) from None



class ProviderClient(bench.Client):
    def allowed_paths(self):
        return {"/health/ready", "/api/v1/auth/login", "/api/v1/auth/me", PATH, PATH + "?include_whatsapp=true"}


def run(tool, revision, selection):
    selected = selected_channels(selection)
    endpoint = PATH + "?include_whatsapp=true" if "WHATSAPP" in selected else PATH
    if type(revision) is not str or not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError(ERROR)
    image = checked("target", lambda: bench.verify_target(tool))
    clients, identities = {}, set()
    for role in ROLES:
        client = checked("authentication", lambda: bench.authenticated_client(tool, role, ProviderClient))
        status, body, error = checked("identity", lambda: client.request("/api/v1/auth/me"))
        identity = body.get("id") if isinstance(body, dict) else None
        if (error or status != 200 or type(identity) is not str
                or str(UUID(identity)) != identity or identity in identities
                or body.get("role") != role):
            raise InspectionFailure("identity")
        identities.add(identity)
        clients[role] = client
    before = checked("snapshot", lambda: bench.snapshot(tool, "operational-pages"))
    anonymous = ProviderClient(tool.source["api_port"])
    status, _, _ = checked("anonymous_access", lambda: anonymous.request(endpoint))
    if status != 401:
        raise InspectionFailure("anonymous_access")
    access = {"anonymous": status}
    primary = None
    for role in ROLES:
        status, body, error = checked("role_access", lambda: clients[role].request(endpoint))
        expected = 200 if role in ("SUPERADMIN", "GERENTE") else 403
        if status != expected:
            raise InspectionFailure("role_access")
        access[role] = status
        if expected == 200:
            if error:
                raise InspectionFailure("role_access")
            checked("diagnostic_schema", lambda: review(body, selected))
            if role == "SUPERADMIN":
                primary = body
    after = checked("snapshot", lambda: bench.snapshot(tool, "operational-pages"))
    if before != after or primary is None:
        raise InspectionFailure("snapshot")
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
    parser.add_argument("--wait-request-window", action="store_true")
    args = parser.parse_args()
    try:
        selected_channels(args.channel)
        if (not re.fullmatch(r"[a-f0-9]{40}", args.revision)
                or args.output.exists() or args.output.is_symlink()):
            raise ValueError(ERROR)
        if args.wait_request_window:
            for _ in range(61):
                time.sleep(1)
        tool = bench.recovery.Recovery()
        result = run(tool, args.revision, args.channel)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        write_report(args.output, result)
    except InspectionFailure as error:
        parser.exit(1, "Local provider inspection rejected at " + error.stage + "; private details omitted.\n")
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        parser.exit(1, ERROR + "\n")
    print("Real provider diagnostics inspected; no external activation or delivery.")


if __name__ == "__main__":
    main()
