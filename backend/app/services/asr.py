# 语音转文字（S5）：本地 faster-whisper
# 为什么不用浏览器 Web Speech API：Chrome 会把音频发到 Google 服务器，国内网络不可达
# （表现为 network 错误）——改成前端 MediaRecorder 录音上传，后端本地模型转写
#
# 设计：
# - 模型懒加载 + 进程内单例：第一次调用才加载（不拖慢启动），之后复用
# - 优先加载 backend/models/faster-whisper-<name> 本地目录（ModelScope 下载），
#   找不到再让 faster-whisper 按名字联网下载（HuggingFace 镜像）
import io
import os
import threading
from pathlib import Path

from app.core.config import get_settings

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # 指向 backend/
_model = None
_model_lock = threading.Lock()        # 保护模型加载（避免并发请求重复加载）
_transcribe_lock = threading.Lock()   # 保护转写（单机 CPU，串行更稳）


class ASRError(Exception):
    """语音识别失败（依赖未安装 / 模型加载失败 / 转写异常）——接口层统一转 503"""


def _model_path_or_name() -> str:
    """本地模型目录存在就用目录，否则返回模型名（交给 faster-whisper 下载）"""
    name = get_settings().whisper_model
    local_dir = BASE_DIR / "models" / f"faster-whisper-{name}"
    if (local_dir / "model.bin").exists():
        return str(local_dir)
    return name


def _get_model():
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is not None:
            return _model
        # 国内网络：默认走 hf-mirror 镜像（用户显式设置了 HF_ENDPOINT 则不覆盖）
        os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:  # 没装依赖时给出可操作的提示而不是 500 堆栈
            raise ASRError("未安装语音识别依赖 faster-whisper，请先执行 pip install faster-whisper") from e
        try:
            # CPU + int8：笔记本可跑；首次加载需要几秒，之后常驻内存
            _model = WhisperModel(_model_path_or_name(), device="cpu", compute_type="int8")
        except Exception as e:
            raise ASRError(f"语音识别模型加载失败：{e}") from e
    return _model


def transcribe(audio_bytes: bytes, filename: str = "audio.webm") -> str:
    """一段录音（webm/ogg/wav/mp3/m4a...）→ 中文文字。阻塞函数，调用方放同步路由里即可"""
    model = _get_model()
    try:
        with _transcribe_lock:
            # BytesIO 作为音频输入：faster-whisper 内部用 PyAV 解码，不依赖 ffmpeg 命令行
            segments, _info = model.transcribe(
                io.BytesIO(audio_bytes),
                language="zh",
                vad_filter=True,  # 过滤静音，避免整段「嗯…」被硬翻出来
                beam_size=5,
                # 提示模型用简体中文 + 课堂语境（Whisper 默认可能输出繁体/英文标点）
                initial_prompt="以下是普通话课堂上的教师发言，请用简体中文转写。",
            )
            text = "".join(seg.text for seg in segments).strip()
    except Exception as e:
        raise ASRError(f"语音转写失败：{e}") from e
    return text
