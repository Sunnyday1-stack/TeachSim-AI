from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "TeachSim AI"
    api_prefix: str = "/api"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # S4 新增：DeepSeek 的配置。key 从 .env 读（环境变量名 = 前缀 TEACHSIM_ + 字段名大写）
    # 默认空字符串：没配 key 时项目照样能启动，只有真调 LLM 的接口才会报错
    deepseek_api_key: str = ""
    llm_model: str = "deepseek-chat"  # deepseek-chat=通用对话模型
    # S5 语音转文字：本地 faster-whisper 模型名（small / base / tiny）。
    # 若 backend/models/faster-whisper-<名字> 目录存在则直接加载本地文件，否则按名字联网下载
    whisper_model: str = "small"
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="TEACHSIM_",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
