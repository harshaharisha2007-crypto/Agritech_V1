"""Pluggable leaf disease inference service (YOLO11n ONNX, Remote Cloud HTTP, or Demo)."""

import io
import json
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from fastapi import HTTPException
from PIL import Image

from app.config import get_settings


class LeafDiseasePredictor:
    """Runs leaf disease inference via local ONNX Runtime, remote HTTP model, or demo mode."""

    def __init__(self) -> None:
        self._session = None
        self._labels: list[str] = []
        self._loaded_model_path: str = ""

    def _load_labels(self, labels_path: Path) -> list[str]:
        if labels_path.exists():
            data = json.loads(labels_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [str(x) for x in data]
            if isinstance(data, dict):
                return [str(data[k]) for k in sorted(data, key=lambda x: int(x))]
        return []

    def _ensure_onnx_session(self) -> None:
        settings = get_settings()
        model_path = Path(settings.model_path)
        if not model_path.is_absolute():
            model_path = Path(__file__).resolve().parent.parent.parent / model_path
        if not model_path.exists():
            raise HTTPException(
                status_code=503,
                detail=(
                    f"ONNX model not found at '{model_path}'. "
                    "Place leaf_disease.onnx in backend/models/ or set AI_MODE=remote / AI_MODE=demo."
                ),
            )

        labels_path = Path(settings.labels_path)
        if not labels_path.is_absolute():
            labels_path = Path(__file__).resolve().parent.parent.parent / labels_path

        if self._session is None or self._loaded_model_path != str(model_path):
            import onnxruntime as ort

            self._session = ort.InferenceSession(
                str(model_path), providers=["CPUExecutionProvider"]
            )
            self._labels = self._load_labels(labels_path)
            self._loaded_model_path = str(model_path)

    def _preprocess_letterbox(self, image_bytes: bytes, size: int) -> np.ndarray:
        """Resize keeping aspect ratio and pad to (size, size) matching Ultralytics YOLO."""
        try:
            image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid image file.") from exc

        orig_w, orig_h = image.size
        scale = min(size / orig_w, size / orig_h)
        new_w, new_h = int(round(orig_w * scale)), int(round(orig_h * scale))
        resized = image.resize((new_w, new_h), Image.Resampling.BILINEAR)

        canvas = Image.new("RGB", (size, size), (114, 114, 114))
        pad_x = (size - new_w) // 2
        pad_y = (size - new_h) // 2
        canvas.paste(resized, (pad_x, pad_y))

        arr = np.asarray(canvas, dtype=np.float32) / 255.0
        arr = np.transpose(arr, (2, 0, 1))  # HWC -> CHW
        return np.expand_dims(arr, axis=0)  # NCHW

    def _decode_onnx_output(self, output: np.ndarray, conf_threshold: float) -> tuple[str, str]:
        # Case 1: Image classification logits/probabilities -> shape (1, num_classes)
        if output.ndim == 2:
            probs = output[0]
            if probs.min() < 0 or probs.max() > 1.0 or abs(float(probs.sum()) - 1.0) > 0.05:
                exp = np.exp(probs - np.max(probs))
                probs = exp / exp.sum()
            cls_idx = int(np.argmax(probs))
            conf = float(probs[cls_idx])
            label = self._labels[cls_idx] if cls_idx < len(self._labels) else f"Class #{cls_idx}"
            return label, f"{max(0.0, min(conf, 1.0)) * 100:.1f}%"

        # Case 2: YOLO11/YOLOv8 detection output -> shape (1, 4+C, N) or (1, N, 4+C)
        if output.ndim == 3:
            preds = output[0]
            if preds.shape[0] < preds.shape[1] and preds.shape[0] > 4:
                preds = preds.T  # -> (N, 4+C)
            class_scores = preds[:, 4:]
            if class_scores.size == 0:
                raise HTTPException(status_code=500, detail="Unexpected YOLO output tensor shape.")

            best_box_idx, cls_idx = np.unravel_index(np.argmax(class_scores), class_scores.shape)
            conf = float(class_scores[best_box_idx, cls_idx])
            if conf < conf_threshold:
                return "No Disease Detected (Likely Healthy Leaf)", "High (no lesions found)"

            cls_idx = int(cls_idx)
            label = self._labels[cls_idx] if cls_idx < len(self._labels) else f"Class #{cls_idx}"
            return label, f"{max(0.0, min(conf, 1.0)) * 100:.1f}%"

        raise HTTPException(status_code=500, detail=f"Unsupported model output shape: {output.shape}")

    async def predict(self, image_bytes: bytes, filename: str = "leaf_scan.jpg") -> dict[str, Any]:
        settings = get_settings()
        mode = settings.ai_mode.lower().strip()

        if mode == "remote":
            if not settings.remote_ai_url:
                raise HTTPException(
                    status_code=503,
                    detail="AI_MODE is 'remote' but REMOTE_AI_URL is not configured.",
                )
            headers = {}
            if settings.remote_ai_token:
                headers["Authorization"] = f"Bearer {settings.remote_ai_token}"
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    settings.remote_ai_url,
                    headers=headers,
                    files={"file": (filename, image_bytes, "image/jpeg")},
                )
                if resp.status_code >= 400:
                    raise HTTPException(status_code=502, detail="Remote AI inference service failed.")
                payload = resp.json()
                return {
                    "diagnosis": str(payload.get("diagnosis") or payload.get("label") or "Unknown"),
                    "confidence": str(payload.get("confidence") or "--"),
                }

        if mode == "onnx":
            self._ensure_onnx_session()
            input_name = self._session.get_inputs()[0].name
            tensor = self._preprocess_letterbox(image_bytes, settings.model_input_size)
            outputs = self._session.run(None, {input_name: tensor})
            label, confidence_text = self._decode_onnx_output(
                outputs[0], settings.model_conf_threshold
            )
            return {
                "diagnosis": label,
                "confidence": confidence_text,
            }

        if mode == "demo":
            image = Image.open(io.BytesIO(image_bytes)).convert("RGB").resize((64, 64))
            arr = np.asarray(image, dtype=np.float32)
            green_ratio = float((arr[:, :, 1] > arr[:, :, 0]).mean())
            if green_ratio > 0.6:
                return {"diagnosis": "Healthy Leaf (Demo Mode)", "confidence": "92.0%"}
            return {"diagnosis": "Leaf Spot Suspected (Demo Mode)", "confidence": "84.5%"}

        raise HTTPException(status_code=500, detail=f"Invalid AI_MODE: {settings.ai_mode}")


predictor = LeafDiseasePredictor()
