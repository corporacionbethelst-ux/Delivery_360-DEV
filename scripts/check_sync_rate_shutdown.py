"""Probe worker retirement only against an explicitly isolated Redis database."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import os
import re
from threading import Event
from types import SimpleNamespace
from urllib.parse import urlparse
from uuid import uuid4

STRATEGIES = ("sliding_window", "fixed_window", "token_bucket")
COUNTS = dict(
    held_reservations=1,
    eval_calls=1,
    client_closes=1,
    denied_during_drain=4,
    denied_during_close=4,
    replacement_rejections=2,
    local_budgets=0,
)
FLAGS = (
    "actual_debit_verified",
    "late_ack_denied",
    "owner_retained_until_close",
    "owner_released_after_close",
    "owner_reopened_after_close",
    "prefix_removed",
)


def require(condition):
    if not condition:
        raise ValueError("Unexpected isolated worker rate observation")


def validate_target(url, allow):
    require(allow is True and isinstance(url, str) and len(url) <= 512)
    parsed = urlparse(url)
    require(parsed.scheme == "redis")
    require(parsed.hostname in {"localhost", "127.0.0.1", "::1", "backend-redis-ci"})
    require(not parsed.username and not parsed.password)
    require(parsed.path == "/15" and not parsed.query and not parsed.fragment)
    require(parsed.port is None or 1 <= parsed.port <= 65535)
    return url


def validate_report(data):
    require(
        isinstance(data, dict)
        and set(data) == {"version", "uid", "strategies", "writes_user_tables"}
    )
    require(type(data["version"]) is int and data["version"] == 1)
    require(type(data["uid"]) is int and data["uid"] >= 0)
    require(data["writes_user_tables"] is False)
    rows = data["strategies"]
    require(isinstance(rows, list) and len(rows) == 3)
    require(
        all(
            isinstance(row, dict) and set(row) == {"strategy", *COUNTS, *FLAGS}
            for row in rows
        )
    )
    require([row["strategy"] for row in rows] == list(STRATEGIES))
    for row in rows:
        for name, value in COUNTS.items():
            require(type(row[name]) is int and row[name] == value)
        require(all(row[name] is True for name in FLAGS))
    return dict(
        version=1,
        strategies=3,
        native_debits=3,
        successful_closes=3,
        no_local_fallback=True,
        no_owner_replacement=True,
    )


def validate_image_result(data, facts):
    result = validate_report(data)
    require(data["uid"] == 10001)
    fields = {
        "container",
        "image",
        "pid",
        "running",
        "restarts",
        "exit_code",
        "oom_killed",
        "runtime_error",
        "started_at",
        "finished_at",
        "user",
        "read_only",
        "cap_drop",
        "security_opt",
    }
    require(isinstance(facts, dict) and set(facts) == fields)
    require(re.fullmatch(r"[a-f0-9]{64}", facts["container"]) is not None)
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", facts["image"]) is not None)
    for key in ["pid", "restarts", "exit_code"]:
        require(type(facts[key]) is int and facts[key] == 0)
    require(
        all(facts[key] is False for key in ["running", "oom_killed", "runtime_error"])
    )
    require(facts["user"] == "10001:10001" and facts["read_only"] is True)
    require(facts["cap_drop"] == ["ALL"])
    require(
        isinstance(facts["security_opt"], list)
        and any(
            x in {"no-new-privileges", "no-new-privileges:true"}
            for x in facts["security_opt"]
        )
    )
    start = datetime.fromisoformat(facts["started_at"].replace("Z", "+00:00"))
    finish = datetime.fromisoformat(facts["finished_at"].replace("Z", "+00:00"))
    require(start.tzinfo is not None and finish.tzinfo is not None and finish >= start)
    return dict(
        **result,
        native_worker_processes=1,
        nonroot_readonly_restrictions_verified=True,
        clean_exit=True
    )


def probe(url, *, allow_isolated_rate_test=False):
    validate_target(url, allow_isolated_rate_test)
    # Imports are delayed: validation and command parsing need no app or Redis IO.
    from redis import Redis
    from app.core.rate_limiter import RateLimiter
    from app.core.sync_rate_budget import SyncRedisRateBudget

    rows = []
    reader = Redis.from_url(url, socket_connect_timeout=0.2, socket_timeout=0.2)
    try:
        for strategy in STRATEGIES:
            namespace = "test.rate186." + uuid4().hex
            committed, acknowledge, closing, finish = (Event() for _ in range(4))
            limiter = RateLimiter()
            calls, closes, owned_replies, independent_replies = [], [], [], []

            def denied():
                values = [
                    limiter.is_allowed("other", 1, 60, name)[0]
                    for name in (*STRATEGIES, "unknown")
                ]
                require(not any(values))
                return len(values)

            def reject_replacement():
                try:
                    with limiter.sync_redis_session(True, url, namespace=namespace):
                        raise AssertionError("Replacement entered during retirement")
                except RuntimeError:
                    return 1

            try:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    try:
                        with limiter.sync_redis_session(True, url, namespace=namespace):
                            budget = limiter._sync_budget
                            client = budget.client
                            evaluate, close = client.eval, client.close

                            def hold_ack(*args):
                                calls.append(1)
                                value = evaluate(*args)
                                owned_replies.append(value[0])
                                require(value[0] == 1)
                                committed.set()
                                require(acknowledge.wait(5))
                                return value

                            def hold_close():
                                closes.append(1)
                                closing.set()
                                require(finish.wait(5))
                                return close()

                            # Keep Redis.__del__ on its original methods; gate
                            # only the budget's calls into the actual client.
                            budget.client = SimpleNamespace(
                                eval=hold_ack, close=hold_close
                            )
                            request = pool.submit(
                                limiter.is_allowed, "one", 1, 60, strategy
                            )
                            require(committed.wait(2))
                        require(
                            limiter._sync_budget is budget
                            and limiter._sync_owner_lock.locked()
                        )
                        held = budget.pending
                        drain_denied = denied()
                        replacements = reject_replacement()

                        def observe(*args):
                            value = reader.eval(*args)
                            independent_replies.append(value[0])
                            return value

                        independent = SyncRedisRateBudget(
                            SimpleNamespace(eval=observe, close=lambda: None),
                            namespace=namespace,
                        )
                        require(not independent.take("one", 1, 60, strategy)[0])
                        independent.close()
                        require(independent_replies == [0])
                        acknowledge.set()
                        require(closing.wait(2))
                        require(
                            budget.pending == 0
                            and limiter._sync_budget is budget
                            and limiter._sync_owner_lock.locked()
                        )
                        close_denied = denied()
                        replacements += reject_replacement()
                        retained = limiter._sync_budget is budget
                    finally:
                        acknowledge.set()
                        finish.set()
                    late_ack_denied = request.result(timeout=2)[0] is False
                released = (
                    limiter._sync_budget is None
                    and not limiter._sync_owner_lock.locked()
                )
                with limiter.sync_redis_session(True, url, namespace=namespace):
                    reopened = limiter._sync_budget is not budget
                require(
                    limiter._sync_budget is None
                    and not limiter._sync_owner_lock.locked()
                )
                row = dict(
                    strategy=strategy,
                    held_reservations=held,
                    eval_calls=len(calls),
                    client_closes=len(closes),
                    denied_during_drain=drain_denied,
                    denied_during_close=close_denied,
                    replacement_rejections=replacements,
                    local_budgets=len(limiter._local.entries),
                    actual_debit_verified=owned_replies == [1]
                    and independent_replies == [0],
                    late_ack_denied=late_ack_denied,
                    owner_retained_until_close=retained,
                    owner_released_after_close=released,
                    owner_reopened_after_close=reopened,
                )
            finally:
                keys = list(reader.scan_iter(match=namespace + ":*"))
                if keys:
                    reader.delete(*keys)
            row["prefix_removed"] = not list(reader.scan_iter(match=namespace + ":*"))
            rows.append(row)
    finally:
        reader.close()
    data = dict(version=1, uid=os.getuid(), strategies=rows, writes_user_tables=False)
    validate_report(data)
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--redis-url", required=True)
    parser.add_argument("--allow-isolated-rate-test", action="store_true")
    args = parser.parse_args(argv)
    url = validate_target(args.redis_url, args.allow_isolated_rate_test)
    print(json.dumps(probe(url, allow_isolated_rate_test=True), sort_keys=True))


if __name__ == "__main__":
    main()
