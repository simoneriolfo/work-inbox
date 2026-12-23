from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select

from app.api.dependencies import Db, LocalWrite
from app.api.schemas import (
    Id,
    LabelInput,
    LabelView,
    ProjectCreate,
    ProjectUpdate,
    ProjectView,
)
from app.db.models import Label, Project, task_label
from app.domain.dates import now_utc
from app.services.task_register import begin_write

router = APIRouter(prefix="/api")


@router.get("/projects", response_model=list[ProjectView])
def projects(db: Db):
    return list(db.scalars(select(Project).order_by(Project.archived_at, Project.name)))


@router.post(
    "/projects", response_model=ProjectView, status_code=201, dependencies=LocalWrite
)
def add_project(fields: ProjectCreate, db: Db):
    project = Project(**fields.model_dump())
    db.add(project)
    db.commit()
    return project


@router.patch(
    "/projects/{project_id}", response_model=ProjectView, dependencies=LocalWrite
)
def update_project(project_id: Id, fields: ProjectUpdate, db: Db):
    begin_write(db)
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, detail="project_not_found")
    project.name = fields.name
    if "description" in fields.model_fields_set:
        project.description = fields.description
    if "archived" in fields.model_fields_set:
        project.archived_at = (
            (project.archived_at or now_utc()) if fields.archived else None
        )
    db.commit()
    return project


@router.get("/labels", response_model=list[LabelView])
def labels(db: Db):
    return list(db.scalars(select(Label).order_by(Label.name)))


@router.post(
    "/labels", response_model=LabelView, status_code=201, dependencies=LocalWrite
)
def add_label(fields: LabelInput, db: Db):
    label = Label(name=fields.name)
    db.add(label)
    db.commit()
    return label


@router.patch("/labels/{label_id}", response_model=LabelView, dependencies=LocalWrite)
def update_label(label_id: Id, fields: LabelInput, db: Db):
    begin_write(db)
    label = db.get(Label, label_id)
    if label is None:
        raise HTTPException(404, detail="label_not_found")
    label.name = fields.name
    db.commit()
    return label


@router.delete("/labels/{label_id}", status_code=204, dependencies=LocalWrite)
def delete_label(label_id: Id, db: Db):
    begin_write(db)
    label = db.get(Label, label_id)
    if label is None:
        raise HTTPException(404, detail="label_not_found")
    if db.scalar(
        select(task_label.c.task_id).where(task_label.c.label_id == label_id).limit(1)
    ):
        raise HTTPException(409, detail="label_in_use")
    db.delete(label)
    db.commit()
    return Response(status_code=204)
