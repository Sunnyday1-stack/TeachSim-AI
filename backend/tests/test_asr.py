# 语音转文字接口测试（S5）：真实转写依赖模型，测试用 monkeypatch 替换转写函数
# 只测接口契约：格式校验、空文件、大小上限、成功返回、模型异常转 503
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.asr import ASRError


@pytest.fixture()
def client() -> TestClient:
    """本接口不碰数据库，直接起 TestClient 即可"""
    with TestClient(app) as c:
        yield c


def test_transcribe_returns_text(client: TestClient, monkeypatch) -> None:
    """正常录音：交给转写服务并返回文字"""
    captured = {}

    def fake_transcribe(audio: bytes, filename: str) -> str:
        captured["size"] = len(audio)
        captured["filename"] = filename
        return "为什么光沿直线传播？"

    monkeypatch.setattr("app.api.asr.transcribe", fake_transcribe)

    resp = client.post(
        "/api/asr/transcribe",
        files={"file": ("speech.webm", b"fake-webm-bytes", "audio/webm")},
    )

    assert resp.status_code == 200
    assert resp.json() == {"text": "为什么光沿直线传播？"}
    assert captured == {"size": len(b"fake-webm-bytes"), "filename": "speech.webm"}


def test_transcribe_rejects_bad_extension_422(client: TestClient) -> None:
    """扩展名白名单：不是音频格式直接 422"""
    resp = client.post(
        "/api/asr/transcribe",
        files={"file": ("evil.exe", b"mz", "application/octet-stream")},
    )
    assert resp.status_code == 422


def test_transcribe_rejects_empty_file_422(client: TestClient) -> None:
    """空录音 422：前端提示重说"""
    resp = client.post(
        "/api/asr/transcribe",
        files={"file": ("speech.webm", b"", "audio/webm")},
    )
    assert resp.status_code == 422


def test_transcribe_rejects_oversize_413(client: TestClient, monkeypatch) -> None:
    """超过 10MB → 413（用极小阈值验证？不用：直接构造 10MB+1 字节的 bytes 也才 10MB）"""
    monkeypatch.setattr("app.api.asr.AUDIO_MAX_SIZE", 10)
    resp = client.post(
        "/api/asr/transcribe",
        files={"file": ("speech.webm", b"0123456789X", "audio/webm")},
    )
    assert resp.status_code == 413


def test_transcribe_model_error_returns_503(client: TestClient, monkeypatch) -> None:
    """模型没装好/转写异常 → 503 + 中文 detail（前端降级为打字）"""

    def fake_transcribe(audio: bytes, filename: str) -> str:
        raise ASRError("语音识别模型加载失败：模型文件不存在")

    monkeypatch.setattr("app.api.asr.transcribe", fake_transcribe)

    resp = client.post(
        "/api/asr/transcribe",
        files={"file": ("speech.webm", b"fake", "audio/webm")},
    )

    assert resp.status_code == 503
    assert "模型加载失败" in resp.json()["detail"]
