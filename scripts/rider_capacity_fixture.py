"""Private fixture commands for the marked testing API; never a production seeder."""

import inspect


def validate_context(data, environment):
    from uuid import UUID
    import re

    if not isinstance(data, dict) or set(data) != {"action", "run_id", "instance"}:
        raise ValueError("Unsupported fixture command")
    if (
        type(data["action"]) is not str
        or data["action"] not in {"seed", "cleanup", "session_tokens"}
        or environment != "testing"
    ):
        raise ValueError("Testing fixture context required")
    if not isinstance(data["instance"], str) or not re.fullmatch(
        r"[a-f0-9]{16}", data["instance"]
    ):
        raise ValueError("Invalid laboratory marker")
    try:
        namespace = UUID(data["run_id"])
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Invalid fixture identity") from None
    if str(namespace) != data["run_id"]:
        raise ValueError("Canonical fixture identity required")
    return namespace


# Executed by Python inside the verified API image. Input travels over stdin;
# tokens return only to the in-memory runner and never enter the public report.
SCRIPT = inspect.getsource(validate_context) + r"""
import asyncio, json, sys
from uuid import UUID, uuid5
from sqlalchemy import select, delete, text
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine
from app.core.security import create_access_token, create_refresh_token, hash_password
from app.models.user import User, UserRole
from app.models.rider import Rider, RiderStatus
from app.models.vehicle import Vehicle
from app.models.order import Order, OrderStatus
from app.services.order_pricing import calculate, apply


async def main():
    data = json.load(sys.stdin)
    namespace = validate_context(data, settings.ENVIRONMENT)

    def identity(kind, index):
        return uuid5(namespace, kind + ":" + str(index))

    users = [identity("user", i) for i in range(50)]
    riders = [identity("rider", i) for i in range(50)]
    orders = [identity("order", i) for i in range(50)]
    tags = ["capacity174:" + str(namespace) + ":" + str(i) for i in range(50)]
    emails = [str(uid) + "@capacity174.invalid" for uid in users]
    async with AsyncSessionLocal() as db:
        if (
            await db.scalar(text("SELECT id FROM local_test_instance"))
            != data["instance"]
        ):
            raise ValueError("Laboratory marker mismatch")
        if data["action"] == "seed":
            for model, ids in [(User, users), (Rider, riders), (Order, orders)]:
                if await db.scalar(select(model.id).where(model.id.in_(ids)).limit(1)):
                    raise ValueError("Fixture identity collision")
            hashed = hash_password(str(namespace) + "-unused-lab-password")
            db.add_all(
                [
                    User(
                        id=uid,
                        email=str(uid) + "@capacity174.invalid",
                        hashed_password=hashed,
                        first_name="Capacity",
                        last_name="Laboratory",
                        role=UserRole.REPARTIDOR,
                        is_active=True,
                        token_version=0,
                    )
                    for uid in users
                ]
            )
            await db.flush()
            db.add_all(
                [
                    Rider(
                        id=rid, user_id=uid, status=RiderStatus.ACTIVO, is_online=True
                    )
                    for rid, uid in zip(riders, users)
                ]
            )
            await db.flush()
            price = calculate(
                [{"name": "Fixture", "quantity": "1", "unit_price": "1.00"}],
                delivery_fee="1.00",
            )
            owned_orders = []
            for i, (oid, rid) in enumerate(zip(orders, riders)):
                order = Order(
                    id=oid,
                    external_id=tags[i],
                    assigned_rider_id=rid,
                    customer_name="Capacity fixture",
                    customer_phone="0000000000",
                    pickup_address="Laboratory origin",
                    delivery_address="Laboratory destination",
                    status=OrderStatus.ASIGNADO,
                    currency_code="USD",
                )
                apply(order, price)
                owned_orders.append(order)
            db.add_all(owned_orders)
            await db.commit()
            result = {
                "sessions": [
                    {
                        "slot": i,
                        "user_id": str(users[i]),
                        "rider_id": str(riders[i]),
                        "order_id": str(orders[i]),
                        "access_token": create_access_token(users[i], token_version=0),
                    }
                    for i in range(50)
                ]
            }
        elif data["action"] == "session_tokens":
            found = list((await db.scalars(select(User).where(User.id.in_(users), User.email.in_(emails)))).all())
            by_id = {user.id: user for user in found}
            if len(by_id) != 50 or any(not by_id[uid].is_active or by_id[uid].role != UserRole.REPARTIDOR or by_id[uid].token_version != 0 for uid in users):
                raise ValueError("Testing session ownership changed")
            result = {"refresh_sessions": [{"slot": i, "user_id": str(uid), "refresh_token": create_refresh_token(uid, token_version=0)} for i,uid in enumerate(users)]}
        else:
            # Delete only deterministic identities reserved by this run. GET-only
            # probes cannot create dependent business records or document files.
            await db.execute(
                delete(Order).where(
                    Order.id.in_(orders),
                    Order.external_id.in_(tags),
                    Order.assigned_rider_id.in_(riders),
                )
            )
            owned_users = select(User.id).where(
                User.id.in_(users), User.email.in_(emails)
            )
            await db.execute(
                delete(Rider).where(
                    Rider.id.in_(riders), Rider.user_id.in_(owned_users)
                )
            )
            await db.execute(
                delete(User).where(User.id.in_(users), User.email.in_(emails))
            )
            await db.commit()
            remaining = 0
            for model, ids in [(User, users), (Rider, riders), (Order, orders)]:
                remaining += len(
                    list(await db.scalars(select(model.id).where(model.id.in_(ids))))
                )
            result = {"remaining_fixture_rows": remaining}
    await engine.dispose()
    return result

# Private framed protocol: incidental library output never becomes JSON input.
from contextlib import redirect_stdout
import re
_output = sys.stdout
try:
    with redirect_stdout(sys.stderr):
        _result = asyncio.run(main())
except Exception as error:
    _known = {'Testing fixture context required': 'invalid_fixture_context',
        'Laboratory marker mismatch': 'marker_mismatch',
        'Fixture identity collision': 'identity_collision'}
    _name = type(error).__name__
    _allowed = {'IntegrityError','ProgrammingError','OperationalError','DBAPIError',
        'ValueError','RuntimeError','OSError','JSONDecodeError','InvalidRequestError'}
    _result = {'fixture_error': _known.get(str(error), _name if _name in _allowed else 'fixture_failed')}
    _state = getattr(getattr(error, 'orig', None), 'sqlstate', None)
    if isinstance(_state, str) and re.fullmatch(r'[0-9A-Z]{5}', _state):
        _result['sqlstate'] = _state
print('CAPACITY174:' + json.dumps(_result), file=_output)
"""
