# 学生预设库接口：预制典型学生 + 老师把调好的学生「存为预设」沉淀复用
# 预设不属于任何课程（全局资源）；前端学生配置页按 knowledge_level 分「高/中/低」三组展示

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.lesson import StudentPreset
from app.schemas.course import StudentPresetIn, StudentPresetOut

router = APIRouter(prefix="/student-presets", tags=["student-presets"])

@router.get("",response_model=list[StudentPresetOut])
def list_presets(db:Session = Depends(get_db)) -> list[StudentPresetOut]:
    """预设列表：新的在前，前端自己按档位分组"""
    presets = db.query(StudentPreset).order_by(StudentPreset.id.desc()).all()
    return [StudentPresetOut.model_validate(p) for p in presets]

@router.post("",response_model=StudentPresetOut)
def create_preset(data: StudentPresetIn,db:Session = Depends(get_db)) -> StudentPresetOut:
    """存为预设。同名不去重（允许两个人设不同的「小林」），靠 id 区分"""
    preset = StudentPreset(
        name=data.name,
        knowledge_level=data.knowledge_level,
        participation=data.participation,
        questioning = data.questioning,
        personality_tags_json = data.personality_tags,
        persona_prompt = data.persona_prompt,
    )    
    db.add(preset)
    db.commit()
    db.refresh(preset)
    return StudentPresetOut.model_validate(preset)

@router.delete("/{preset_id}", status_code=204)
def delete_preset(preset_id: int,db:Session = Depends(get_db)):
    """删除预设：全局资源，不影响任何课程里已导入的学生"""
    preset = db.get(StudentPreset, preset_id)
    if preset is None:
        raise HTTPException(status_code=404, detail="预设不存在")
    db.delete(preset)
    db.commit()