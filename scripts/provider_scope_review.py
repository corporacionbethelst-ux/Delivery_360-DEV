"""Review proposed channels against local diagnostics, without provider activation."""
import argparse
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .report_io import read_report, write_report
else:
    from report_io import read_report, write_report

ERROR = "Provider configuration review rejected; private content omitted."
LAYOUTS = {
    "EMAIL": ("SMTP", ("mail_enabled", "host", "port", "authentication", "sender", "tls", "timeout")),
    "SMS": ("TWILIO", ("account_sid", "auth_token", "sender", "sdk", "timeout")),
    "PUSH": ("FCM", ("credentials_reference", "credentials_file", "sdk", "timeout")),
    "WHATSAPP": ("META", ("channel_enabled", "phone_number_id", "graph_version", "access_token", "sdk", "timeout")),
}
STATES = {"ok", "missing", "invalid", "disabled"}
EXTERNAL_CHECKS = (
    "target_configuration", "authorised_acceptance", "rejection_without_sent",
    "ambiguous_result_review", "recipient_lifecycle", "reconciliation_and_receipt",
)


def require(condition):
    if not condition:
        raise ValueError(ERROR)


def record(data, keys):
    require(type(data) is dict and set(data) == set(keys))
    return data


def selected_channels(value):
    require(type(value) is list and len(value) <= 4)
    require(all(type(v) is str and v in LAYOUTS for v in value))
    require(len(value) == len(set(value)))
    return [channel for channel in LAYOUTS if channel in value]


def diagnostics(data):
    record(data, ("version", "scope", "external_delivery_verified", "checked_at",
                  "notifications_enabled", "providers"))
    require(type(data["version"]) is int and data["version"] == 1)
    require(data["scope"] == "local_only" and data["external_delivery_verified"] is False)
    require(type(data["notifications_enabled"]) is bool)
    require(type(data["checked_at"]) is str)
    stamp = datetime.fromisoformat(data["checked_at"].replace("Z", "+00:00"))
    require(stamp.tzinfo is not None and stamp.utcoffset() == timezone.utc.utcoffset(stamp))
    require(type(data["providers"]) is list and len(data["providers"]) in (3, 4))
    channels = {}
    for item in data["providers"]:
        row = record(item, ("channel", "provider", "state", "checks"))
        channel = row["channel"]
        require(type(channel) is str and channel in LAYOUTS and channel not in channels)
        provider, codes = LAYOUTS[channel]
        require(row["provider"] == provider)
        require(type(row["checks"]) is list and len(row["checks"]) == len(codes))
        checks = {}
        for value in row["checks"]:
            check = record(value, ("code", "state"))
            require(type(check["code"]) is str and check["code"] in codes and check["code"] not in checks)
            require(type(check["state"]) is str and check["state"] in STATES)
            checks[check["code"]] = check["state"]
        if channel == "EMAIL":
            require(checks["mail_enabled"] in ("ok", "disabled"))
        if channel == "WHATSAPP":
            require(checks["channel_enabled"] in ("ok", "disabled"))
        paused = not data["notifications_enabled"] or (
            channel == "EMAIL" and checks["mail_enabled"] == "disabled"
        ) or (channel == "WHATSAPP" and checks["channel_enabled"] == "disabled")
        expected = "paused" if paused else "locally_configured" if all(v == "ok" for v in checks.values()) else "incomplete"
        require(row["state"] == expected)
        channels[channel] = dict(
            provider=provider, local_state=expected,
            blocking_checks=[code for code in codes if checks[code] != "ok"],
        )
    require({"EMAIL", "SMS", "PUSH"} <= set(channels))
    return channels


def review(data, selection):
    selected = selected_channels(selection)
    channels = diagnostics(data)
    require(set(selected) <= set(channels))
    return dict(
        schema=1, scope="proposed_notification_provider_review",
        selected_channels=selected, selection_approved=False,
        locally_configured_selected=(
            all(channels[c]["local_state"] == "locally_configured" for c in selected)
            if selected else None
        ),
        channels=channels,
        external_checks={c: {key: "pending" for key in EXTERNAL_CHECKS} for c in selected},
        otp_email_configuration_verified=False,
        credentials_verified=False, external_delivery_verified=False,
        provider_receipt_verified=False, authenticity_verified=False,
        production_scope_verified=False, providers_homologated=False, changes_readiness=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("diagnostics", type=Path)
    parser.add_argument("--expected-diagnostics-sha256", required=True)
    parser.add_argument("--channel", action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        selected_channels(args.channel)
        data, digest = read_report(args.diagnostics, expected_digest=args.expected_diagnostics_sha256, limit=32768)
        result = review(data, args.channel)
        result["input_sha256"] = digest
        write_report(args.output, result)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        parser.exit(1, ERROR + "\n")
    print("Proposed channels reviewed locally; activation and external homologation remain pending.")


if __name__ == "__main__":
    main()
