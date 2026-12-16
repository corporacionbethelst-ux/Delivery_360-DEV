"""Exclusive physical documents for the existing marked fifty-rider fixture."""

import inspect

if __package__:
    from .rider_capacity_fixture import validate_context
else:
    from rider_capacity_fixture import validate_context


def document_plan(run_id, instance):
    from uuid import UUID, uuid5

    namespace = UUID(run_id)
    types = ("LICENCIA", "DOCUMENTO_IDENTIDAD", "REGISTRO_VEHICULO", "SEGURO")
    return [
        dict(
            rider_id=str(uuid5(namespace, "rider:" + str(i))),
            user_id=str(uuid5(namespace, "user:" + str(i))),
            run_id=run_id,
            instance=instance,
            documents=[
                dict(
                    id=str(uuid5(namespace, "mixed182:" + str(i) + ":" + kind)),
                    type=kind,
                    filename="mixed182-" + kind.lower() + ".pdf",
                )
                for kind in types
            ],
        )
        for i in range(50)
    ]


def fixture_pdf():
    return b"%PDF-1.4\n% Synthetic laboratory document, not a personal record\n%%EOF\n"


def check_directory(root, item):
    """Validate before deleting anything; missing files permit partial cleanup retries."""
    import json

    folder = root / item["rider_id"]
    if folder.is_symlink():
        raise ValueError("Unowned document directory")
    if not folder.exists():
        return False
    marker = folder / ".mixed182.json"
    if not folder.is_dir() or marker.is_symlink() or not marker.is_file():
        raise ValueError("Missing ownership marker")
    if marker.stat().st_size > 8192 or json.loads(marker.read_text()) != item:
        raise ValueError("Different ownership marker")
    allowed = {d["filename"] for d in item["documents"]} | {".mixed182.json"}
    if any(p.name not in allowed for p in folder.iterdir()):
        raise ValueError("Unknown document file")
    for doc in item["documents"]:
        file = folder / doc["filename"]
        if file.is_symlink() or (
            file.exists()
            and (
                not file.is_file()
                or file.stat().st_size != len(fixture_pdf())
                or file.read_bytes() != fixture_pdf()
            )
        ):
            raise ValueError("Different document bytes")
    return True


def create_files(root, plan):
    import json

    if root.is_symlink() or not root.is_dir():
        raise ValueError("Existing document volume required")
    if any(
        (root / p["rider_id"]).exists() or (root / p["rider_id"]).is_symlink()
        for p in plan
    ):
        raise ValueError("Document directory collision")
    for item in plan:
        folder = root / item["rider_id"]
        folder.mkdir()  # Exclusive; never adopt an existing folder.
        with (folder / ".mixed182.json").open("x") as f:
            json.dump(item, f, sort_keys=True)
        for doc in item["documents"]:
            with (folder / doc["filename"]).open("xb") as f:
                f.write(fixture_pdf())


def remove_files(root, plan):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Existing document volume required")
    # Preflight the entire cohort before removing a single file.
    present = [item for item in plan if check_directory(root, item)]
    for item in present:
        check_directory(root, item)
        folder = root / item["rider_id"]
        for doc in item["documents"]:
            (folder / doc["filename"]).unlink(missing_ok=True)
        (folder / ".mixed182.json").unlink()
        folder.rmdir()  # Unknown entries cause failure; never recursive deletion.


SCRIPT = (
    "\n".join(
        inspect.getsource(fn)
        for fn in (
            validate_context,
            document_plan,
            fixture_pdf,
            check_directory,
            create_files,
            remove_files,
        )
    )
    + r"""
import asyncio,json,sys
from pathlib import Path
from uuid import UUID
from sqlalchemy import select,delete,text,or_
from app.core.config import settings
from app.core.database import AsyncSessionLocal,engine
from app.models.user import User
from app.models.rider import Rider
from app.models.vehicle import Vehicle
from app.models.order import Order
from app.models.rider_document import RiderDocument,DocumentType,DocumentStatus
from app.services.document_review import document_readiness_error

async def main():
    data=json.load(sys.stdin)
    validate_context(data,settings.ENVIRONMENT)
    plan=document_plan(data['run_id'],data['instance'])
    root=Path('uploads')/'documents'
    if Path('uploads').is_symlink() or root.is_symlink() or not root.is_dir():
        raise ValueError('Existing document volume required')
    riders=[UUID(p['rider_id']) for p in plan]
    expected={d['id']:(p,d) for p in plan for d in p['documents']}
    ids=[UUID(d) for d in expected]
    async with AsyncSessionLocal() as db:
        if await db.scalar(text('SELECT id FROM local_test_instance')) != data['instance']:
            raise ValueError('Laboratory marker mismatch')
        owners=list((await db.execute(select(Rider.id,Rider.user_id,User.email).join(User,User.id==Rider.user_id).where(Rider.id.in_(riders)))).all())
        owned={str(row.id):row for row in owners}
        for p in plan:
            row=owned.get(p['rider_id'])
            if row and (str(row.user_id)!=p['user_id'] or row.email!=p['user_id']+'@capacity174.invalid'):
                raise ValueError('Unowned rider')
        docs=list(await db.scalars(select(RiderDocument).where(or_(RiderDocument.rider_id.in_(riders),RiderDocument.id.in_(ids)))))
        if data['action']=='seed':
            if len(owners)!=50 or docs:
                raise ValueError('Document fixture collision')
            create_files(root,plan)
            db.add_all([RiderDocument(id=UUID(d['id']),rider_id=UUID(p['rider_id']),type=DocumentType(d['type']),status=DocumentStatus.APROBADO,file_url='/uploads/documents/'+p['rider_id']+'/'+d['filename']) for p in plan for d in p['documents']])
            await db.commit()
            for rid in riders:
                if await document_readiness_error(db,rid):
                    raise ValueError('Document eligibility failed')
            result={'approved_documents':200,'physical_files':200,'eligible_riders':50}
        else:
            for doc in docs:
                if str(doc.id) not in expected:
                    raise ValueError('Unknown document row')
                p,d=expected[str(doc.id)]
                if str(doc.rider_id)!=p['rider_id'] or doc.type.value!=d['type'] or doc.status!=DocumentStatus.APROBADO or doc.file_url!='/uploads/documents/'+p['rider_id']+'/'+d['filename']:
                    raise ValueError('Different document row')
                if str(doc.rider_id) not in owned:
                    raise ValueError('Missing document owner')
            for p in plan:
                check_directory(root,p)
            await db.execute(delete(RiderDocument).where(RiderDocument.id.in_(ids)))
            await db.commit()
            remove_files(root,plan)
            remaining=len(list(await db.scalars(select(RiderDocument.id).where(or_(RiderDocument.rider_id.in_(riders),RiderDocument.id.in_(ids))))))
            result={'remaining_document_rows':remaining,'remaining_document_folders':sum((root/p['rider_id']).exists() or (root/p['rider_id']).is_symlink() for p in plan)}
    await engine.dispose()
    return result

from contextlib import redirect_stdout
output=sys.stdout
try:
    with redirect_stdout(sys.stderr):
        result=asyncio.run(main())
except Exception:
    result={'fixture_error':'document_fixture_failed'}
print('MIXED182:'+json.dumps(result),file=output)
"""
)
