# AI Model Weights Directory

Place your trained leaf disease model here before building the Docker image (or mount `./models:/app/models` via `docker-compose.yml`).

## Recommended Setup (`AI_MODE=onnx`)
1. Export your PyTorch / Ultralytics YOLO / TensorFlow model to ONNX:
   - **Ultralytics YOLO (cls or detect):** `yolo export model=best.pt format=onnx imgsz=224`
   - **PyTorch:** `torch.onnx.export(...)`
2. Rename the file to `leaf_disease.onnx` (or update `MODEL_PATH` in `.env`).
3. Create `labels.json` as a JSON list of class names in exact index order:
   ```json
   [
     "Healthy Leaf",
     "Tomato Early Blight",
     "Tomato Late Blight",
     "Rice Bacterial Leaf Blight"
   ]
   ```
4. Set `AI_MODE=onnx` in `.env` (or in Hugging Face Space / AWS environment variables).

## Using an Existing Cloud Model (`AI_MODE=remote`)
If your model already runs on another server or Hugging Face Inference endpoint, set:
- `AI_MODE=remote`
- `REMOTE_AI_URL=https://your-model-endpoint/predict`
- `REMOTE_AI_TOKEN=optional_bearer_token`
