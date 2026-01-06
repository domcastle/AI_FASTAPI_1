from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
import requests
import os
import uuid

KIE_API_URL = "https://api.kie.ai/api/v1/veo/generate"
KIE_API_KEY = os.getenv("KIE_API_KEY")

BASE_DIR = "/opt/veo"
VIDEO_DIR = f"{BASE_DIR}/videos"

os.makedirs(VIDEO_DIR, exist_ok=True)

app = FastAPI(title="Veo3.1 Video Gateway")

# 간단한 상태 저장 (실서비스면 DB/Redis)
TASKS = {}

# -----------------------------
# 1. 비디오 생성 요청
# -----------------------------
@app.post("/veo/generate")
def generate_video(prompt: str):
    payload = {
        "prompt": prompt,
        "model": "veo3_fast",
        "callBackUrl": "http://YOUR_PUBLIC_IP:8000/veo/callback"
    }

    headers = {
        "Authorization": f"Bearer {KIE_API_KEY}",
        "Content-Type": "application/json"
    }

    r = requests.post(KIE_API_URL, json=payload, headers=headers)
    r.raise_for_status()

    data = r.json()
    task_id = data["data"]["taskId"]

    TASKS[task_id] = {
        "status": "QUEUED",
        "video": None
    }

    return {"task_id": task_id, "status": "QUEUED"}

# -----------------------------
# 2. 콜백 수신
# -----------------------------
@app.post("/veo/callback")
def veo_callback(payload: dict):
    code = payload.get("code")
    data = payload.get("data", {})
    task_id = data.get("taskId")

    if task_id not in TASKS:
        return {"code": 200}

    if code == 200:
        urls = data.get("info", {}).get("resultUrls", [])
        if urls:
            video_url = urls[0]
            filename = f"{task_id}.mp4"
            filepath = f"{VIDEO_DIR}/{filename}"

            # 다운로드
            r = requests.get(video_url, stream=True)
            with open(filepath, "wb") as f:
                for chunk in r.iter_content(8192):
                    f.write(chunk)

            TASKS[task_id]["status"] = "DONE"
            TASKS[task_id]["video"] = filename
    else:
        TASKS[task_id]["status"] = "FAILED"

    return {"code": 200}

# -----------------------------
# 3. 상태 조회
# -----------------------------
@app.get("/veo/status/{task_id}")
def get_status(task_id: str):
    return TASKS.get(task_id, {"error": "not found"})

# -----------------------------
# 4. 비디오 스트리밍
# -----------------------------
@app.get("/veo/video/{task_id}")
def get_video(task_id: str):
    task = TASKS.get(task_id)
    if not task or not task.get("video"):
        return {"error": "video not ready"}

    path = f"{VIDEO_DIR}/{task['video']}"
    return FileResponse(path, media_type="video/mp4")

