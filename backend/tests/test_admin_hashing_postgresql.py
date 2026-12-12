"""Independent committed policy changes and real lock waits around admin bcrypt."""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text, func, delete

from app.api.v1 import users, riders
from app.core.security import verify_password
from app.core.vehicle_revision import vehicle_revision
from app.models.user import User, UserRole
from app.models.vehicle import Vehicle
from app.services.user_revision import lock_user
from app.services.fleet_assignment import lock_vehicles
from tests.admin_hash_probe import PASSWORD, admin_hash_probe  # noqa: F401
from tests.test_wallet_postgresql import pg_wallets  # noqa: F401
from tests.test_account_hashing_postgresql import blocked_by


@pytest.fixture
async def admin_pg(pg_wallets):
    sessions, _, _ = pg_wallets
    async with sessions() as db:
        original = (await db.execute(select(User.__table__).order_by(User.id))).all()
        actor = User(
            email="admin170@example.test",
            hashed_password="original-actor",
            first_name="Admin",
            last_name="170",
            role=UserRole.GERENTE,
        )
        target = User(
            email="target170@example.test",
            hashed_password="original-target",
            first_name="Target",
            last_name="170",
            role=UserRole.OPERADOR,
            reset_token="original-reset",
        )
        db.add_all([actor, target])
        await db.commit()
        context = SimpleNamespace(sessions=sessions, actor=actor.id, target=target.id)
    yield context
    async with sessions() as db:
        assert (
            await db.execute(
                select(User.__table__)
                .where(User.id.in_([r.id for r in original]))
                .order_by(User.id)
            )
        ).all() == original


def body():
    return dict(
        email="created170@example.com",
        password=PASSWORD,
        first_name="Created",
        last_name="170",
        phone="+584121700000",
        vehicle_type="MOTO",
        vehicle_plate="PG170",
    )


async def attempt(fixture, kind, *, target=None):
    async with fixture.sessions() as db:
        actor = await db.get(User, fixture.actor)
        try:
            if kind == "user":
                return await users.create_user(
                    users.UserCreateBody(**body()), db, actor
                )
            if kind == "rider":
                return await riders.create_rider(
                    riders.RiderCreate(**body()), db, actor
                )
            return await users.update_user_password(
                str(target or fixture.target),
                users.UserPasswordBody(password=PASSWORD),
                db,
                actor,
            )
        except HTTPException as error:
            await db.rollback()
            return error


async def change_actor(fixture, change):
    async with fixture.sessions() as db:
        actor = await db.get(User, fixture.actor)
        if change == "epoch":
            actor.token_version += 1
        elif change == "inactive":
            actor.is_active = False
        elif change == "demoted":
            actor.role = UserRole.OPERADOR
        elif change == "promoted":
            actor.role = UserRole.SUPERADMIN
        elif change == "deleted":
            await db.execute(delete(User).where(User.id == actor.id))
        elif change == "metadata":
            actor.first_name = "Confirmed metadata"
        await db.commit()


async def untouched_target_and_no_creation(fixture):
    async with fixture.sessions() as db:
        target = await db.get(User, fixture.target)
        if target:
            assert (
                target.hashed_password == "original-target"
                and target.token_version == 0
                and target.reset_token == "original-reset"
            )
        assert (
            await db.scalar(
                select(User.id).where(User.email == "created170@example.com")
            )
            is None
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["user", "rider", "password"])
@pytest.mark.parametrize(
    "change", ["epoch", "inactive", "demoted", "promoted", "deleted"]
)
async def test_admin_hashing_rechecks_committed_actor_without_writes(
    admin_pg, admin_hash_probe, kind, change
):
    async with admin_hash_probe.checkpoint.run(attempt(admin_pg, kind)) as task:
        await change_actor(admin_pg, change)
    error = task.result()
    assert isinstance(error, HTTPException) and error.status_code == (
        403 if change in ["demoted", "promoted"] else 401
    )
    await untouched_target_and_no_creation(admin_pg)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["user", "password"])
async def test_admin_hashing_allows_confirmed_nonsecurity_metadata(
    admin_pg, admin_hash_probe, kind
):
    async with admin_hash_probe.checkpoint.run(attempt(admin_pg, kind)) as task:
        await change_actor(admin_pg, "metadata")
    assert isinstance(task.result(), dict)
    async with admin_pg.sessions() as db:
        user = await db.scalar(
            select(User).where(
                User.id == admin_pg.target
                if kind == "password"
                else User.email == "created170@example.com"
            )
        )
        assert verify_password(PASSWORD, user.hashed_password)
        assert (await db.get(User, admin_pg.actor)).first_name == "Confirmed metadata"


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["superadmin", "deleted"])
async def test_admin_hashing_rechecks_target_after_hash(
    admin_pg, admin_hash_probe, change
):
    async with admin_hash_probe.checkpoint.run(attempt(admin_pg, "password")) as task:
        async with admin_pg.sessions() as db:
            target = await db.get(User, admin_pg.target)
            if change == "deleted":
                await db.execute(delete(User).where(User.id == target.id))
            else:
                target.role = UserRole.SUPERADMIN
            await db.commit()
    assert isinstance(task.result(), HTTPException) and task.result().status_code == (
        404 if change == "deleted" else 403
    )
    await untouched_target_and_no_creation(admin_pg)


@pytest.mark.asyncio
async def test_admin_self_refresh_cannot_adopt_a_revoked_epoch(
    admin_pg, admin_hash_probe
):
    async with admin_hash_probe.checkpoint.run(
        attempt(admin_pg, "password", target=admin_pg.actor)
    ) as task:
        await change_actor(admin_pg, "epoch")
    assert isinstance(task.result(), HTTPException) and task.result().status_code == 401
    async with admin_pg.sessions() as db:
        actor = await db.get(User, admin_pg.actor)
        assert actor.token_version == 1 and actor.hashed_password == "original-actor"


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["epoch", "inactive", "demoted", "target_role"])
async def test_admin_policy_rechecked_after_real_target_lock_wait(
    admin_pg, admin_hash_probe, monkeypatch, change
):
    waiting = asyncio.Queue()
    real = users.lock_user

    async def observed(db, uid):
        await waiting.put(await db.scalar(select(func.pg_backend_pid())))
        return await real(db, uid)

    monkeypatch.setattr(users, "lock_user", observed)
    async with admin_pg.sessions() as holder:
        owner = await holder.scalar(select(func.pg_backend_pid()))
        target = await lock_user(holder, admin_pg.target)

        async def mutate_after_wait():
            await blocked_by(admin_pg.sessions, await waiting.get(), owner)
            if change == "target_role":
                target.role = UserRole.SUPERADMIN
            else:
                await change_actor(admin_pg, change)
            await holder.commit()

        async with asyncio.timeout(30), asyncio.TaskGroup() as group:
            async with admin_hash_probe.checkpoint.run(
                attempt(admin_pg, "password")
            ) as task:
                group.create_task(mutate_after_wait())
    assert isinstance(task.result(), HTTPException) and task.result().status_code == (
        403 if change in ["demoted", "target_role"] else 401
    )
    await untouched_target_and_no_creation(admin_pg)


@pytest.mark.asyncio
async def test_admin_email_reservation_serializes_creation_through_hash(
    admin_pg, admin_hash_probe
):
    waiting = asyncio.Queue()

    async def competing():
        async with admin_pg.sessions() as db:
            await waiting.put(await db.scalar(select(func.pg_backend_pid())))
            actor = await db.get(User, admin_pg.actor)
            try:
                return await users.create_user(
                    users.UserCreateBody(**body()), db, actor
                )
            except HTTPException as error:
                return error

    async def owning():
        async with admin_pg.sessions() as db:
            owner.append(await db.scalar(select(func.pg_backend_pid())))
            return await users.create_user(
                users.UserCreateBody(**body()), db, await db.get(User, admin_pg.actor)
            )

    owner = []
    async with asyncio.timeout(30), asyncio.TaskGroup() as group:
        async with admin_hash_probe.checkpoint.run(owning()) as first:
            other = group.create_task(competing())
            await blocked_by(admin_pg.sessions, await waiting.get(), owner[0])
            assert not other.done()
    assert (
        isinstance(first.result(), dict)
        and isinstance(other.result(), HTTPException)
        and other.result().status_code == 409
    )
    assert len(admin_hash_probe.calls) == 1


@pytest.mark.asyncio
async def test_two_admins_cross_target_without_actor_lock_cycle(
    admin_pg, admin_hash_probe
):
    async with admin_pg.sessions() as db:
        (await db.get(User, admin_pg.target)).role = UserRole.GERENTE
        await db.commit()
    other = SimpleNamespace(
        sessions=admin_pg.sessions, actor=admin_pg.target, target=admin_pg.actor
    )

    async def both():
        return await asyncio.gather(
            attempt(admin_pg, "password"), attempt(other, "password")
        )

    async with admin_hash_probe.checkpoint.run(both()) as tasks:
        await admin_hash_probe.entered.get()
        await admin_hash_probe.entered.get()
    results = tasks.result()
    assert any(isinstance(r, dict) for r in results)
    assert all(
        isinstance(r, dict) or isinstance(r, HTTPException) and r.status_code == 401
        for r in results
    )
    async with admin_pg.sessions() as db:
        for uid, result in zip([admin_pg.target, admin_pg.actor], results):
            user = await db.get(User, uid)
            assert user.token_version == int(isinstance(result, dict))
            if isinstance(result, dict):
                assert verify_password(PASSWORD, user.hashed_password)


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["epoch", "demoted"])
async def test_admin_rider_creation_rechecks_after_real_vehicle_wait(
    admin_pg, admin_hash_probe, monkeypatch, change
):
    async with admin_pg.sessions() as db:
        connection = await db.connection()
        await connection.run_sync(Vehicle.__table__.create)
        await db.execute(text("ALTER TABLE riders ADD COLUMN assigned_vehicle_id UUID"))
        vehicle = Vehicle(
            plate="ADMIN170",
            type="MOTO",
            model="Test",
            color="Blue",
            year=2025,
            status="ACTIVO",
        )
        db.add(vehicle)
        await db.commit()
        vid, revision = vehicle.id, vehicle_revision(vehicle)
    real = riders.lock_vehicles
    waiting = asyncio.Queue()

    async def observed(db, ids):
        await waiting.put(await db.scalar(select(func.pg_backend_pid())))
        return await real(db, ids)

    monkeypatch.setattr(riders, "lock_vehicles", observed)

    async def create():
        async with admin_pg.sessions() as db:
            try:
                data = body()
                data.update(
                    vehicle_ownership_type="EMPRESA",
                    assigned_vehicle_id=vid,
                    expected_vehicle_revision=revision,
                )
                return await riders.create_rider(
                    riders.RiderCreate(**data), db, await db.get(User, admin_pg.actor)
                )
            except HTTPException as error:
                await db.rollback()
                return error

    async with admin_pg.sessions() as holder:
        owner = await holder.scalar(select(func.pg_backend_pid()))
        await lock_vehicles(holder, {vid})

        async def revoke():
            await blocked_by(admin_pg.sessions, await waiting.get(), owner)
            await change_actor(admin_pg, change)
            await holder.commit()

        async with asyncio.timeout(30), asyncio.TaskGroup() as group:
            async with admin_hash_probe.checkpoint.run(create()) as task:
                group.create_task(revoke())
    assert isinstance(task.result(), HTTPException) and task.result().status_code == (
        401 if change == "epoch" else 403
    )
    await untouched_target_and_no_creation(admin_pg)
    async with admin_pg.sessions() as db:
        assert (await db.get(Vehicle, vid)).rider_id is None
