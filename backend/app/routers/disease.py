"""Leaf disease detection and scan history endpoints."""

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.database import ScanHistory, get_db
from app.services.ai_model import predictor

router = APIRouter(tags=["Disease AI"])

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB


@router.post("/analyze-leaf")
async def analyze_leaf(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if file.content_type and not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Uploaded file must be an image.")

    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image is empty.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds 10 MB limit.")

    result = await predictor.predict(image_bytes, filename=file.filename or "leaf_scan.jpg")

    record = ScanHistory(
        diagnosis=result["diagnosis"],
        confidence=result["confidence"],
    )
    db.add(record)
    db.commit()

    return result


@router.get("/scan-history")
def get_scan_history(
    limit: int = Query(default=5, ge=1, le=50),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ScanHistory)
        .order_by(ScanHistory.timestamp.desc(), ScanHistory.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "data": [
            {
                "diagnosis": row.diagnosis,
                "confidence": row.confidence,
                "timestamp": row.timestamp.isoformat(),
            }
            for row in rows
        ]
    }
