# 课程接口：创建 / 查询 / 修订课程 + 学生名单整批替换
# 对应设计书 7.3 接口表：POST /api/courses、GET/PUT /api/courses/{id}、PUT .../students
# 注意：项目内 import 一律从 app. 开始（uvicorn/pytest 的工作目录是 backend/，根包是 app）

import io  # docx 不是普通文本，要先用 BytesIO 包成文件对象喂给 python-docx
import shutil
import uuid
from pathlib import Path

from docx import Document  # python-docx：解析 .docx（S4 教案上传用）
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.lesson import Course, StudentProfile
from app.schemas.course import (
    CourseCreate,
    CourseOut,
    CourseSummary,
    CourseUpdate,
    LessonPlanOut,
    LessonStepsIn,
    StudentProfileIn,
    course_to_out,
)
from app.services.llm_client import LLMError, chat_json
from app.services.prompts import build_lesson_plan_prompt

# 图片课件 + HTML 幻灯片白名单（一页一个文件；不收 reveal.js 整包——
# 整包翻页发生在 iframe 内部，后端拿不到逐页 slide_change 事件）
SLIDE_ALLOWED_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".html", ".htm"}  # 小写后缀白名单
SLIDE_MAX_SIZE = 5 * 1024 * 1024   # 单张上限 5MB
SLIDE_MAX_COUNT = 30               # 每门课课件总数上限

# prefix="/courses"：本文件所有路由的 URL 前面自动带上 /courses（外层再拼上 /api）
router = APIRouter(prefix="/courses", tags=["courses"])


def _get_course_or_404(db: Session, course_id: int) -> Course:
    """公共小工具：按 id 查课程，查不到抛 404（永远不返回 null 让前端猜）

    它是普通函数不是路由，所以不写 Depends——db 由调用它的路由传进来。
    Depends 只出现在路由函数的参数里
    """
    course = db.get(Course, course_id)  # db.get = 按主键查，会话缓存里有就不发 SQL
    if course is None:
        raise HTTPException(status_code=404, detail="课程不存在")
    return course


@router.post("", response_model=CourseOut)
def create_course(data: CourseCreate, db: Session = Depends(get_db)) -> CourseOut:
    """创建课程（可同时带初始学生名单，也可以之后在学生配置页单独设）"""
    # 第一步：造课程草稿——这只是内存对象，数据库里还没有这一行
    course = Course(
        title=data.title,
        subject=data.subject,
        grade=data.grade,
        duration_minutes=data.duration_minutes,
        objectives_json=data.objectives,  # 接口名 → 存储名（_json 留在数据库层）
        concepts_json=data.concepts,
        lesson_steps_json=data.lesson_steps,

    )
    db.add(course)  # 把草稿挂到会话上（还没发 SQL）
    db.flush()  # 推给数据库执行 INSERT：拿到自增 id，但事务未提交、可回滚

    # 第二步：学生是独立的表——循环逐个造草稿并盖上课课程编号
    # （建班级群不会自动拉人进群，Course 和 StudentProfile 是两行不同的表）
    for student_in in data.students:
        db.add(
            StudentProfile(
                course_id=course.id,  # flush 之后这里才有值，否则是 None
                name=student_in.name,
                knowledge_level=student_in.knowledge_level,
                participation=student_in.participation,
                questioning=student_in.questioning,
                personality_tags_json=student_in.personality_tags,
                persona_prompt=student_in.persona_prompt,
            )
        )

    # 第三步：盖章（永久化）+ 重新拉取课程（让 students 关系可访问）
    db.commit()
    db.refresh(course)
    return course_to_out(course)  # ORM 对象 → 出参面单


@router.get("/{course_id}", response_model=CourseOut)
def get_course(course_id: int, db: Session = Depends(get_db)) -> CourseOut:
    """查询单个课程详情。GET 请求没有请求体，参数只有路径 id + 依赖注入的 db"""
    return course_to_out(_get_course_or_404(db, course_id))


@router.put("/{course_id}", response_model=CourseOut)
def update_course(
    course_id: int, data: CourseUpdate, db: Session = Depends(get_db)
) -> CourseOut:
    """修订课程结构（教学目标 / 知识点 / 步骤等），学生名单走独立接口"""
    course = _get_course_or_404(db, course_id)
    # 全量覆盖：PUT 的语义就是「用这份新内容整体替换」
    course.title = data.title
    course.subject = data.subject
    course.grade = data.grade
    course.duration_minutes = data.duration_minutes
    course.objectives_json = data.objectives
    course.concepts_json = data.concepts
    course.lesson_steps_json = data.lesson_steps
    db.commit()
    db.refresh(course)
    return course_to_out(course)


@router.put("/{course_id}/students", response_model=CourseOut)
def replace_students(
    course_id: int,
    # 入参必须是 schema（StudentProfileIn），不能用 ORM 模型——那是存储层的类，
    # 要求 id / course_id 必填，会污染接口契约
    students: list[StudentProfileIn],
    db: Session = Depends(get_db),
) -> CourseOut:
    """整批替换学生名单。语义是「正式设定班级」，所以在这里强制 3-5 人"""
    course = _get_course_or_404(db, course_id)

    # 集合级规则放接口层：单个学生对象不知道全班人数；
    # 且 CourseCreate 允许空名单（保住「先建课后配学生」的两步流程）
    if not 3 <= len(students) <= 5:
        raise HTTPException(status_code=422, detail="学生数量必须在 3-5 名之间")

    # 清空旧名单：ORM 顺着 cascade="all, delete-orphan" 逐个发 DELETE（与外键约束无关）
    course.students.clear()
    for student_in in students:
        db.add(
            StudentProfile(
                course_id=course.id,
                name=student_in.name,
                knowledge_level=student_in.knowledge_level,
                participation=student_in.participation,
                questioning=student_in.questioning,
                personality_tags_json=student_in.personality_tags,
                persona_prompt=student_in.persona_prompt,
            )
        )
    db.commit()
    db.refresh(course)
    return course_to_out(course)

@router.get("", response_model=list[CourseSummary])
def list_courses(db: Session = Depends(get_db)) -> list[CourseSummary]:
    """课程列表：最新创建的在前"""
    courses = db.query(Course).order_by(Course.created_at.desc()).all()
    return [
        CourseSummary(
            id=c.id,
            title=c.title,
            subject=c.subject,
            grade=c.grade,
            duration_minutes=c.duration_minutes,
            created_at=c.created_at,
            # 访问 .students 触发惰性加载：每门课单独发一条 SELECT 数人数
            # 这就是 N+1 查询——课程多了会慢，但 MVP 阶段几十门课无所谓
            # （优化手段是 SQL 聚合 count，这里先不引入，知道有这回事就行）
            student_count=len(c.students),
            # 完成度三格（S5）：slides_json / lesson_steps_json 是本行自带的 JSON 列，
            # len() 不发额外 SQL——这就是它们能放进摘要面单而 objectives 不能的原因
            slide_count=len(c.slides_json),
            step_count=len(c.lesson_steps_json),
        )
        for c in courses
    ]

# === S3 新增：图片课件上传 ===

@router.post("/{course_id}/slides",response_model=CourseOut)
def upload_slides(
    course_id: int,
    # File(...) = multipart 表单里的文件列表，前端 FormData 里 append 多个 "files"
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
)->CourseOut:
    """批量上传图片课件。每张独立校验（扩展名/大小），一张不合格整批拒绝"""
    course = _get_course_or_404(db, course_id)
    #规则1：总数上限 = 已有的+这次传的
    if len(course.slides_json) + len(files) > SLIDE_MAX_COUNT:
        raise HTTPException(status_code=422, detail=f"最多只能上传 {SLIDE_MAX_COUNT} 张课件")
    # 存储目录：backend/uploads/courses/{course_id}/
    # 相对路径基于工作目录 backend/；parents=True 连父目录一起建，exist_ok 目录已存在不报错
    save_dir = Path("uploads")/"courses"/str(course_id)
    save_dir.mkdir(parents=True, exist_ok=True)

    new_slides = []
    for f in files:
        # 规则 2：扩展名白名单——从「文件名」取后缀而不是从 MIME 判断
        # （MIME 由客户端自报，可以伪造；后缀至少是我们自己说了算的一道闸）
        ext = Path(f.filename or "").suffix.lower()
        if ext not in SLIDE_ALLOWED_EXTS:
            raise HTTPException(status_code=422, detail=f"不支持的课件格式：{f.filename}（仅支持 png/jpg/jpeg/webp/html）")
        # 规则 3：大小校验。f.file 是 UploadFile 背后真正的文件句柄，同步接口里直接读
        content = f.file.read()
        if len(content) > SLIDE_MAX_SIZE:
            raise HTTPException(status_code=422, detail=f"图片大小不能超过 {SLIDE_MAX_SIZE//1024//1024}MB")
        # 规则 4：uuid 重命名——文件名完全不使用用户输入
        disk_name = f"{uuid.uuid4().hex}{ext}"
        (save_dir / disk_name).write_bytes(content)

        new_slides.append(
            {
                "title": f.filename,  # 展示名保留原文，磁盘名才用 uuid
                "image_path": f"/api/uploads/courses/{course_id}/{disk_name}",
            }
        )
    # 关键：JSON 列必须整体重新赋值（不能 append 后指望 SQLAlchemy 察觉变化）
    course.slides_json = course.slides_json + new_slides
    db.commit()
    db.refresh(course)
    return course_to_out(course)
    
@router.delete("/{course_id}", status_code=204)
def delete_course(course_id: int, db: Session = Depends(get_db)) -> None:
    """删除课程：ORM 级联删 students 和 sessions，
    sessions 自己又级联删 states/transcript/events/report——一条链删到底"""
    course = _get_course_or_404(db, course_id)

    # 磁盘课件也一并清掉（ignore_errors：目录不存在不报错，比如从没传过课件）
    shutil.rmtree(Path("uploads") / "courses" / str(course_id), ignore_errors=True)

    db.delete(course)  # 顺着两层 cascade 逐个发 DELETE，不是数据库外键干的（S1 结论）
    db.commit()
    # 204 = 成功但无返回体，前端不需要读任何内容


# === S4 新增：教案上传 → AI 建议步骤 ===

LESSON_PLAN_ALLOWED_EXTS = {".txt", ".md", ".docx"}  # 教案格式白名单
LESSON_PLAN_MAX_SIZE = 2 * 1024 * 1024               # 教案文件上限 2MB（纯文本够大了）
LESSON_PLAN_MAX_CHARS = 20000                        # 喂给 LLM 的正文上限（太长贵且慢，教案不该超）


def _extract_plan_text(filename: str, content: bytes) -> str:
    """从上传的教案文件里抽纯文本。txt/md 直接解码，docx 走 python-docx"""
    ext = Path(filename or "").suffix.lower()
    if ext == ".docx":
        # docx 本质是个 zip 压缩包，Document() 把非空段落逐段读出来拼成正文
        doc = Document(io.BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    # txt/md：教案是中文，优先 utf-8；失败再退 gbk（老 Windows 记事本默认编码）
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return content.decode("gbk", errors="replace")


@router.post("/{course_id}/lesson-plan", response_model=LessonPlanOut)
def generate_lesson_plan(
    course_id: int,
    file: UploadFile = File(...),  # 单文件：教案只有一份，和课件的多文件列表区分开
    db: Session = Depends(get_db),
) -> LessonPlanOut:
    """上传教案 → LLM 分析 → 返回建议步骤。注意：不落库！
    AI 只出建议，老师确认编辑后才存（答辩叙事：AI 辅助备课、教师定稿）"""
    course = _get_course_or_404(db, course_id)

    # 校验 1：扩展名白名单（和课件上传同一套路：从文件名取后缀，不信任 MIME）
    ext = Path(file.filename or "").suffix.lower()
    if ext not in LESSON_PLAN_ALLOWED_EXTS:
        raise HTTPException(status_code=422, detail=f"不支持的教案格式：{file.filename}（仅支持 txt/md/docx）")

    # 校验 2：文件大小
    content = file.file.read()
    if len(content) > LESSON_PLAN_MAX_SIZE:
        raise HTTPException(status_code=422, detail="教案文件不能超过 2MB")

    # 校验 3：抽出来的正文要有货、不能太长
    text = _extract_plan_text(file.filename, content)
    if len(text.strip()) < 10:
        raise HTTPException(status_code=422, detail="教案内容太少，提取不到有效文字")
    if len(text) > LESSON_PLAN_MAX_CHARS:
        raise HTTPException(status_code=422, detail=f"教案过长（超过 {LESSON_PLAN_MAX_CHARS} 字），请精简后上传")

    # prompt 从 prompts.py 拼装（reference 参数是留给 RAG 的槽位，现在不传）
    system, user_prompt = build_lesson_plan_prompt(course, text)
    try:
        result = chat_json(system, user_prompt, temperature=0.3)
    except LLMError as e:
        raise HTTPException(status_code=502, detail=f"AI 分析失败：{e}") from e

    # LLM 的输出不可全信：json_object 模式只保证是 JSON，不保证字段名对。
    # steps 必须是非空字符串列表，不合规格就当 AI 失败处理。
    # （Pydantic v2 提醒：response_model 校验的是我们返回的值，拦不住 dict 缺字段，
    # 所以在进 schema 之前手动验——多余字段会被静默忽略，缺字段/类型不对得自己看）
    steps = result.get("steps") if isinstance(result, dict) else None
    if not isinstance(steps, list) or not steps or not all(isinstance(s, str) and s.strip() for s in steps):
        raise HTTPException(status_code=502, detail="AI 返回的步骤格式异常，请重试")
    # text 一并返回：老师要能对照教案原文检查 AI 的分析是否靠谱（S4 联调反馈）
    return LessonPlanOut(steps=[s.strip() for s in steps], text=text)


@router.put("/{course_id}/lesson-steps", response_model=CourseOut)
def save_lesson_steps(
    course_id: int,
    data: LessonStepsIn,  # 请求体面单：{"lesson_steps": [...]}，1-12 步在 schema 里已校验
    db: Session = Depends(get_db),
) -> CourseOut:
    """老师确认后的步骤保存。轻量接口：只动步骤这一列，不用整包 PUT /courses/{id}"""
    course = _get_course_or_404(db, course_id)
    course.lesson_steps_json = data.lesson_steps  # JSON 列整体重新赋值（S3 的老规矩）
    db.commit()
    db.refresh(course)
    return course_to_out(course)