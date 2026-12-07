# 课程接口：创建 / 查询 / 修订课程 + 学生名单整批替换
# 对应设计书 7.3 接口表：POST /api/courses、GET/PUT /api/courses/{id}、PUT .../students
# 注意：项目内 import 一律从 app. 开始（uvicorn/pytest 的工作目录是 backend/，根包是 app）

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.lesson import Course, StudentProfile
from app.schemas.course import (
    CourseCreate,
    CourseOut,
    CourseSummary,
    CourseUpdate,
    StudentProfileIn,
    course_to_out,
)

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
        )
        for c in courses
    ]