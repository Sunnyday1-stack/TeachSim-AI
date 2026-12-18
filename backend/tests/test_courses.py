# 课程接口测试。核心技巧：用 dependency_overrides 把 get_db 替换成内存库，
# 接口代码零改动、不污染磁盘上的 teachsim.db
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client():
    # StaticPool：整个测试共享同一条内存连接。
    # 不加的话每个请求各自连一个全新的空内存库，接口之间数据互相看不见
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    # 依赖注入的价值时刻：正式 get_db 被替换成测试版，路由代码毫不知情
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _course_payload() -> dict:
    """一份符合 CourseCreate 的完整请求体（3 名学生）"""
    return {
        "title": "光的直线传播",
        "subject": "物理",
        "grade": "初二",
        "duration_minutes": 10,
        "objectives": ["理解光沿直线传播"],
        "concepts": ["光的直线传播"],
        "lesson_steps": ["导入", "新授", "小结"],
        "students": [
            {
                "name": "小林",
                "knowledge_level": "intermediate",
                "participation": "high",
                "questioning": "low",
                "personality_tags": ["curious"],
            },
            {
                "name": "小安静",
                "knowledge_level": "beginner",
                "participation": "low",
                "questioning": "low",
                "personality_tags": ["shy"],
            },
            {
                "name": "小追问",
                "knowledge_level": "beginner",
                "participation": "medium",
                "questioning": "high",
                "personality_tags": ["curious"],
            },
        ],
    }


def test_create_course_with_students(client: TestClient) -> None:
    resp = client.post("/api/courses", json=_course_payload())

    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] > 0
    assert body["objectives"] == ["理解光沿直线传播"]  # 存储名 _json 没有泄露到接口
    assert len(body["students"]) == 3
    assert body["students"][0]["course_id"] == body["id"]


def test_create_course_rejects_bad_knowledge_level(client: TestClient) -> None:
    payload = _course_payload()
    payload["students"][0]["knowledge_level"] = "顶级"  # 不在 Literal 白名单里

    resp = client.post("/api/courses", json=payload)

    assert resp.status_code == 422


def test_get_course_404(client: TestClient) -> None:
    resp = client.get("/api/courses/999")

    assert resp.status_code == 404


def test_update_course(client: TestClient) -> None:
    course_id = client.post("/api/courses", json=_course_payload()).json()["id"]

    resp = client.put(
        f"/api/courses/{course_id}",
        json={
            "title": "光的直线传播（修订）",
            "objectives": ["目标A"],
            "concepts": ["概念A"],
            "lesson_steps": ["步骤A"],
        },
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "光的直线传播（修订）"
    assert body["students"][0]["name"] == "小林"  # 课程修订不影响学生名单


def test_replace_students_rejects_2_students(client: TestClient) -> None:
    course_id = client.post("/api/courses", json=_course_payload()).json()["id"]
    only_two = _course_payload()["students"][:2]

    resp = client.put(f"/api/courses/{course_id}/students", json=only_two)

    assert resp.status_code == 422


def test_replace_students_replaces_whole_list(client: TestClient) -> None:
    course_id = client.post("/api/courses", json=_course_payload()).json()["id"]
    new_students = [
        {
            "name": "新甲",
            "knowledge_level": "advanced",
            "participation": "high",
            "questioning": "medium",
            "personality_tags": [],
        },
        {
            "name": "新乙",
            "knowledge_level": "beginner",
            "participation": "low",
            "questioning": "low",
            "personality_tags": ["shy"],
        },
        {
            "name": "新丙",
            "knowledge_level": "intermediate",
            "participation": "medium",
            "questioning": "high",
            "personality_tags": [],
        },
    ]

    resp = client.put(f"/api/courses/{course_id}/students", json=new_students)

    assert resp.status_code == 200
    names = [s["name"] for s in resp.json()["students"]]
    assert names == ["新甲", "新乙", "新丙"]  # 旧名单（小林们）已被整批替换


def test_list_courses_returns_summary_newest_first(client: TestClient) -> None:
    """课程列表：轻量面单 + 最新创建在前"""
    first_id = client.post("/api/courses", json=_course_payload()).json()["id"]
    second_payload = _course_payload()
    second_payload["title"] = "第二门课"
    second_payload["students"] = []  # 空名单课程也允许（先建课后配学生）
    second_payload["lesson_steps"] = ["导入"]  # 故意和第一门不同，验完成度字段
    second_id = client.post("/api/courses", json=second_payload).json()["id"]

    resp = client.get("/api/courses")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 2
    assert [c["id"] for c in body] == [second_id, first_id]  # 倒序：新的在前

    newest = body[0]
    assert newest["student_count"] == 0  # 摘要里的人数来自学生表，不是猜的
    assert newest["slide_count"] == 0    # 还没传课件
    assert newest["step_count"] == 1     # 完成度数字直接在摘要里，前端不用再发详情请求
    assert newest["title"] == "第二门课"
    # 摘要面单不该泄露完整详情字段（存/传分离的契约检查）
    assert "students" not in newest
    assert "objectives" not in newest

    oldest = body[1]
    assert oldest["student_count"] == 3  # _course_payload 带了 3 名学生
    assert oldest["step_count"] == 3


def test_list_courses_slide_count_updates_after_upload(client: TestClient) -> None:
    """上传课件后重拉列表，slide_count 要跟着变——完成度三格的数据源就是摘要接口"""
    course_id = client.post("/api/courses", json=_course_payload()).json()["id"]
    assert client.get("/api/courses").json()[0]["slide_count"] == 0

    client.post(
        f"/api/courses/{course_id}/slides",
        files=[_file_part("第1页.png"), _file_part("第2页.png")],
    )

    body = client.get("/api/courses").json()
    assert body[0]["slide_count"] == 2


def test_list_courses_empty(client: TestClient) -> None:
    """空库时课程列表返回空数组，而不是 404——列表查无数据是正常态"""
    resp = client.get("/api/courses")

    assert resp.status_code == 200
    assert resp.json() == []


# === S3 图片课件上传 ===

# 假 PNG：后端不解析图片内容（后缀说了算），只要字节能落盘就行
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 100


@pytest.fixture()
def sandbox_uploads(tmp_path, monkeypatch):
    """把工作目录切到临时目录，让所有磁盘写入都落在 tmp 里。

    为什么必须切目录：接口里的 Path("uploads") 是相对路径（相对当前工作目录），
    而内存库里的 course_id 从 1 开始分配——和开发者真实课件目录 uploads/courses/1 撞车。
    删除课程测试会 rmtree 这个目录，于是把真实课件一起删掉（2026-12-10 踩过这个坑，
    用户的 3 页 HTML 课件被测试清掉）。切到 tmp 后，StaticFiles 的相对目录也跟着走，
    上传 → 静态取回的端到端断言依然成立。
    """
    monkeypatch.chdir(tmp_path)
    yield


def _file_part(name: str, content: bytes = PNG_BYTES, mime: str = "image/png"):
    """构造一个 multipart 文件字段：(字段名, (文件名, 字节流, MIME))"""
    return ("files", (name, io.BytesIO(content), mime))


@pytest.mark.usefixtures("sandbox_uploads")
class TestUploadSlides:
    def test_upload_slides_success(self, client: TestClient) -> None:
        """上传成功：面单带 slides、磁盘文件用 uuid 重命名、原文件名只留展示"""
        course_id = client.post("/api/courses", json=_course_payload()).json()["id"]

        resp = client.post(
            f"/api/courses/{course_id}/slides",
            files=[_file_part("光的直线传播.png"), _file_part("细胞结构.jpg", mime="image/jpeg")],
        )

        assert resp.status_code == 200
        slides = resp.json()["slides"]
        assert len(slides) == 2  # Pydantic v2 静默忽略多余 kwarg 的教训：字段必须断言
        first = slides[0]
        assert first["title"] == "光的直线传播.png"  # 展示名保留原文
        assert first["image_path"].startswith(f"/api/uploads/courses/{course_id}/")
        # uuid 重命名：磁盘名不含原文件名（用户输入不参与路径构造的直接证据）
        assert "光的直线传播" not in first["image_path"]
        # 磁盘上真的有这个文件：URL /api/uploads/<相对路径> = 磁盘 uploads/<相对路径>
        assert (Path("uploads") / first["image_path"].removeprefix("/api/uploads/")).exists()

    def test_upload_slides_rejects_bad_extension(self, client: TestClient) -> None:
        """扩展名不在白名单 → 422，且整批拒绝（合格的也不入库）"""
        course_id = client.post("/api/courses", json=_course_payload()).json()["id"]

        resp = client.post(
            f"/api/courses/{course_id}/slides",
            files=[_file_part("好图.png"), _file_part("坏图.gif")],
        )

        assert resp.status_code == 422
        assert client.get(f"/api/courses/{course_id}").json()["slides"] == []

    def test_upload_slides_rejects_oversize(self, client: TestClient) -> None:
        """单张超过 5MB → 422"""
        course_id = client.post("/api/courses", json=_course_payload()).json()["id"]
        big = b"0" * (5 * 1024 * 1024 + 1)  # 恰好比上限多 1 字节

        resp = client.post(
            f"/api/courses/{course_id}/slides",
            files=[_file_part("大图.png", content=big)],
        )

        assert resp.status_code == 422
        assert client.get(f"/api/courses/{course_id}").json()["slides"] == []

    def test_upload_slides_rejects_over_30(self, client: TestClient) -> None:
        """总数超 30 → 422（一次传 31 张，已有的 0 张 + 本次 31 张 > 30）"""
        course_id = client.post("/api/courses", json=_course_payload()).json()["id"]

        resp = client.post(
            f"/api/courses/{course_id}/slides",
            files=[_file_part(f"第{i}页.png") for i in range(31)],
        )

        assert resp.status_code == 422

    def test_uploaded_slide_served_statically(self, client: TestClient) -> None:
        """上传后通过 image_path 走 /api/uploads 静态挂载能取回原字节（端到端闭环）"""
        course_id = client.post("/api/courses", json=_course_payload()).json()["id"]

        resp = client.post(
            f"/api/courses/{course_id}/slides",
            files=[_file_part("取回测试.png")],
        )
        assert resp.status_code == 200

        image_path = resp.json()["slides"][0]["image_path"]
        served = client.get(image_path)

        assert served.status_code == 200
        assert served.content == PNG_BYTES

    def test_upload_html_slide_served_statically(self, client: TestClient) -> None:
        """HTML 幻灯片（S3 增补）：上传后静态取回 text/html，课堂页按后缀用 iframe 渲染"""
        course_id = client.post("/api/courses", json=_course_payload()).json()["id"]
        html_bytes = "<!doctype html><html><body><h1>第一页</h1></body></html>".encode("utf-8")

        resp = client.post(
            f"/api/courses/{course_id}/slides",
            files=[_file_part("第1页.html", content=html_bytes, mime="text/html")],
        )

        assert resp.status_code == 200
        slide = resp.json()["slides"][0]
        assert slide["image_path"].endswith(".html")
        served = client.get(slide["image_path"])
        assert served.status_code == 200
        assert "text/html" in served.headers["content-type"]
        assert served.content == html_bytes


@pytest.mark.usefixtures("sandbox_uploads")
class TestDeleteCourse:
    """课程删除（S3 增补）：一条 ORM 级联链删到底，磁盘课件同步清理"""

    def test_delete_course_returns_204_and_cascades(self, client: TestClient) -> None:
        course_id = client.post("/api/courses", json=_course_payload()).json()["id"]
        session_id = client.post("/api/sessions", json={"course_id": course_id}).json()["id"]
        client.post(f"/api/sessions/{session_id}/start")  # 制造会话子资源（session_start 事件）

        resp = client.delete(f"/api/courses/{course_id}")
        assert resp.status_code == 204  # 成功但无返回体，resp.json() 会炸所以不断言 body

        # 课程没了：404 而不是返回 null 让前端猜
        assert client.get(f"/api/courses/{course_id}").status_code == 404
        # 级联链生效：课程下的会话也没了（孤儿数据静默残留是删除功能最大的暗坑）
        remaining = [
            s for s in client.get("/api/sessions").json() if s["course_id"] == course_id
        ]
        assert remaining == []
        # 二次删除：资源不存在 → 404
        assert client.delete(f"/api/courses/{course_id}").status_code == 404

    def test_delete_course_removes_slide_files_from_disk(self, client: TestClient) -> None:
        course_id = client.post("/api/courses", json=_course_payload()).json()["id"]

        upload = client.post(
            f"/api/courses/{course_id}/slides",
            files=[_file_part("待清理.png")],
        )
        assert upload.status_code == 200
        disk_dir = Path("uploads") / "courses" / str(course_id)
        assert disk_dir.exists()  # 前置确认：上传后磁盘真的有目录

        assert client.delete(f"/api/courses/{course_id}").status_code == 204
        assert not disk_dir.exists()  # 删除后磁盘课件一并清掉，不留垃圾文件
