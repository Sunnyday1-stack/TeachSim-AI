from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # 指向 backend/
DATABASE_URL = f"sqlite:///{BASE_DIR / 'teachsim.db'}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _seed_presets()

def _seed_presets() -> None:
    """首次启动播种预设学生（表空才播种，之后老师删了不复活）。
    import 写在函数体内：models 顶层 import 了本文件的 Base，
    顶层互相 import 会转圈（循环导入），函数内 import 没这个问题"""
    from app.models.lesson import StudentPreset

    db = SessionLocal()
    try:
        if db.query(StudentPreset).count() > 0:
            return
        seeds = [
            # —— 低水平（beginner）——
            StudentPreset(
                name="小懵懂", knowledge_level="beginner", participation="medium",
                questioning="low", personality_tags_json=["curious"],
                persona_prompt="你刚接触这门课，很多概念第一次听说。你会用生活里的直觉去理解，但经常想当然理解错。说话简单直白，不懂就坦白说不懂。",
            ),
            StudentPreset(
                name="小马虎", knowledge_level="beginner", participation="high",
                questioning="low", personality_tags_json=["careless"],
                persona_prompt="你上课很积极但总是粗心，回答常常漏掉关键条件或者把概念记串。被纠正后能马上改，但下次还会犯新的小错。",
            ),
            # —— 中水平（intermediate）——
            StudentPreset(
                name="小稳定", knowledge_level="intermediate", participation="medium",
                questioning="medium", personality_tags_json=["steady"],
                persona_prompt="你学过基础内容，能复述课堂要点，但深入追问就吃力。回答稳重靠谱，话不多但基本正确。",
            ),
            StudentPreset(
                name="小害羞", knowledge_level="intermediate", participation="low",
                questioning="low", personality_tags_json=["shy"],
                persona_prompt="你其实听得懂，但特别不敢举手。被点名时会紧张，回答短小、声音小，答对了也缺乏自信，经常以「应该是吧……」结尾。",
            ),
            # —— 高水平（advanced）——
            StudentPreset(
                name="小学霸", knowledge_level="advanced", participation="high",
                questioning="high", personality_tags_json=["curious", "active"],
                persona_prompt="你基础扎实反应快，喜欢在理解之后进一步追问边界情况（比如换个条件还成立吗），把问题递回给老师。",
            ),
            StudentPreset(
                name="小较真", knowledge_level="advanced", participation="medium",
                questioning="high", personality_tags_json=["critical"],
                persona_prompt="你爱钻牛角尖，喜欢抓住老师表述里不严谨的细节发问，语气礼貌但问题尖锐，是课堂的「质量监督员」。",
            ),
        ]
        db.add_all(seeds)
        db.commit()
    finally:
        db.close()