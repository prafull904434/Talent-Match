"""Helpers shared by routers."""
from fastapi import HTTPException, UploadFile, status

from app.config import get_settings
from app.models import Job
from app.schemas import JobOut
from app.services.parser import UnsupportedFileError, extract_text


async def read_upload_text(file: UploadFile) -> str:
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"{file.filename}: file too large")
    try:
        text = extract_text(file.filename or "upload.txt", data)
    except UnsupportedFileError as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc))
    except Exception as exc:  # noqa: BLE001 - corrupt PDF/DOCX etc.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{file.filename}: could not read file ({exc})")
    if len(text) < 50:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"{file.filename}: almost no text found (scanned image PDFs need OCR first)")
    return text


def job_out(job: Job) -> JobOut:
    return JobOut(id=job.id, company_id=job.company_id, company_name=job.company.name, title=job.title,
                  description=job.description, status=job.status, error=job.error, is_open=job.is_open,
                  requirements=job.requirements or {}, created_at=job.created_at)
