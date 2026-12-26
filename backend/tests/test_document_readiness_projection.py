"""Fresh eligibility values and bounded file reads without administrative loading."""

from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import delete, event, select, update

from tests.test_document_uploads import submissions  # noqa: F401
from tests.test_private_documents import documents  # noqa: F401
from tests.test_document_review import ready_set
from app.core.document_files import resolve_document_file
from app.models.rider import RiderStatus
from app.models.rider_document import RiderDocument, DocumentType, DocumentStatus
from app.services import document_review as service


@pytest.fixture
async def ready_documents(submissions):
    _, db, ctx = submissions
    await ready_set(db, ctx, rider_status=RiderStatus.ACTIVO)
    await db.execute(
        update(RiderDocument).values(
            status=DocumentStatus.APROBADO, updated_at=datetime.utcnow()
        )
    )
    await db.commit()
    return db, ctx


@pytest.mark.asyncio
async def test_readiness_selects_only_required_columns(ready_documents):
    db, ctx = ready_documents
    await db.execute(
        update(RiderDocument).values(
            rejection_reason="legacy metadata " * 4096, updated_at=datetime.utcnow()
        )
    )
    await db.commit()
    statements = []

    def observe(conn, cursor, statement, parameters, context, executemany):
        statements.append(" ".join(statement.lower().split()))

    engine = db.sync_session.bind
    event.listen(engine, "before_cursor_execute", observe)
    try:
        assert await service.document_readiness_error(db, ctx["rider_id"]) is None
    finally:
        event.remove(engine, "before_cursor_execute", observe)
    reads = [
        q
        for q in statements
        if q.startswith("select ") and " from rider_documents " in q
    ]
    assert len(reads) == 1
    assert reads[0].split(" from ")[0].removeprefix("select ").split(", ") == [
        "rider_documents.rider_id",
        "rider_documents.type",
        "rider_documents.status",
        "rider_documents.file_url",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["status", "file_url"])
async def test_readiness_uses_database_values_despite_stale_entity(
    ready_documents, change
):
    db, ctx = ready_documents
    doc = await db.get(RiderDocument, ctx["doc_id"])
    old_url = doc.file_url
    values = (
        {"status": DocumentStatus.RECHAZADO}
        if change == "status"
        else {"file_url": None}
    )
    await db.execute(
        update(RiderDocument)
        .where(RiderDocument.id == doc.id)
        .values(**values, updated_at=datetime.utcnow())
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    assert doc.status == DocumentStatus.APROBADO and doc.file_url == old_url
    expected = (
        "Todos los documentos requeridos deben estar aprobados"
        if change == "status"
        else "Un documento requerido no tiene archivo disponible"
    )
    assert await service.document_readiness_error(db, ctx["rider_id"]) == expected


@pytest.mark.asyncio
async def test_readiness_does_not_prefetch_file_contents(ready_documents):
    db, ctx = ready_documents
    rows = await service.rider_documents(db, ctx["rider_id"])
    for doc in rows:
        resolve_document_file(doc.rider_id, doc.file_url).write_bytes(
            b"%PDF" + b"x" * 65536
        )
    positions = []
    original = Path.open

    class ObservedFile:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            return self.handle

        def __exit__(self, *args):
            try:
                positions.append(getattr(self.handle, "raw", self.handle).tell())
            finally:
                self.handle.close()

    def observe(path, *args, **kwargs):
        return ObservedFile(original(path, *args, **kwargs))

    with patch.object(Path, "open", observe):
        assert await service.document_readiness_error(db, ctx["rider_id"]) is None
    assert positions == [1] * len(DocumentType), positions


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["delete", "empty"])
async def test_readiness_rechecks_files_after_previous_success(ready_documents, change):
    db, ctx = ready_documents
    assert await service.document_readiness_error(db, ctx["rider_id"]) is None
    if change == "delete":
        ctx["old_file"].unlink()
    else:
        ctx["old_file"].write_bytes(b"")
    expected = (
        "Un documento requerido no está disponible"
        if change == "delete"
        else "Un documento requerido está vacío"
    )
    assert await service.document_readiness_error(db, ctx["rider_id"]) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["missing", "duplicate", "rejected", "no_url"])
async def test_readiness_metadata_failures_do_not_open_files(ready_documents, change):
    db, ctx = ready_documents
    if change == "missing":
        await db.execute(
            delete(RiderDocument).where(RiderDocument.type == DocumentType.SEGURO)
        )
        expected = "Faltan documentos requeridos: SEGURO"
    elif change == "duplicate":
        db.add(
            RiderDocument(
                rider_id=ctx["rider_id"],
                type=DocumentType.LICENCIA,
                status=DocumentStatus.APROBADO,
                file_url=ctx["old_reference"],
            )
        )
        expected = "Hay documentos duplicados que requieren revisión"
    else:
        values = (
            {"status": DocumentStatus.RECHAZADO}
            if change == "rejected"
            else {"file_url": None}
        )
        await db.execute(
            update(RiderDocument)
            .where(RiderDocument.id == ctx["doc_id"])
            .values(**values, updated_at=datetime.utcnow())
        )
        expected = (
            "Todos los documentos requeridos deben estar aprobados"
            if change == "rejected"
            else "Un documento requerido no tiene archivo disponible"
        )
    await db.commit()
    with patch.object(
        service,
        "_availability_error",
        side_effect=AssertionError("Metadata failure must precede file reads"),
    ) as availability:
        assert await service.document_readiness_error(db, ctx["rider_id"]) == expected
        availability.assert_not_called()


@pytest.mark.asyncio
async def test_administrative_reader_keeps_full_entities_and_metadata(ready_documents):
    db, ctx = ready_documents
    await db.execute(
        update(RiderDocument)
        .where(RiderDocument.id == ctx["doc_id"])
        .values(rejection_reason="Administrative history", updated_at=datetime.utcnow())
    )
    await db.commit()
    rows = await service.rider_documents(db, ctx["rider_id"])
    assert len(rows) == len(DocumentType) and all(
        isinstance(row, RiderDocument) for row in rows
    )
    doc = next(row for row in rows if row.id == ctx["doc_id"])
    assert (
        doc.rejection_reason == "Administrative history" and doc.created_at is not None
    )
