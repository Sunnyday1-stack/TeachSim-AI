# 语音转文字接口（S5）：前端 MediaRecorder 录音 → 上传 → 本地 Whisper 转写
# 替代浏览器 Web Speech API（它把音频发 Google 服务器，国内不可达）
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.schemas.asr import ASROut
from app.services.asr import ASRError, transcribe

AUDIO_MAX_SIZE = 10 * 1024 * 1024  # 10MB：课堂一句话录音远小于此（兜底防大文件）
AUDIO_ALLOWED_EXTS = {".webm", ".ogg", ".wav", ".mp3", ".m4a", ".mp4", ".flac"}

router = APIRouter(prefix="/asr", tags=["asr"])


@router.post("/transcribe", response_model=ASROut)
def transcribe_audio(file: UploadFile = File(...)) -> ASROut:
    """上传一段录音，返回识别文字。所有失败都返回中文 detail，前端弹提示即可"""
    ext = Path(file.filename or "").suffix.lower()
    if ext not in AUDIO_ALLOWED_EXTS:
        raise HTTPException(
            status_code=422,
            detail=f"不支持的音频格式：{ext or '未知'}（支持 webm / ogg / wav / mp3 / m4a / mp4 / flac）",
        )
    audio = file.file.read()
    if not audio:
        raise HTTPException(status_code=422, detail="录音内容为空")
    if len(audio) > AUDIO_MAX_SIZE:
        raise HTTPException(status_code=413, detail="录音文件过大（上限 10MB），请缩短后重试")
    try:
        text = transcribe(audio, file.filename or "speech.webm")
    except ASRError as e:
        # 模型没装好/加载失败/转写异常 → 503，前端降级为打字输入
        raise HTTPException(status_code=503, detail=str(e)) from e
    return ASROut(text=text)
