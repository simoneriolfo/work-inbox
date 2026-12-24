from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from app.domain.tasks import Priority, TaskStatus

Id = Annotated[int, Field(gt=0)]
Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
LabelName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
Body = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)
]
Person = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Reason = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class DateOnly(Input):
    kind: Literal["date"]
    value: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]

    @field_validator("value")
    @classmethod
    def validate_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value


class DateWithTime(Input):
    kind: Literal["datetime"]
    value: Annotated[
        str,
        Field(
            pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(Z|[+-]\d{2}:\d{2})?$"
        ),
    ]

    @field_validator("value")
    @classmethod
    def validate_datetime(cls, value: str) -> str:
        datetime.fromisoformat(value)
        return value


Temporal = Annotated[DateOnly | DateWithTime, Field(discriminator="kind")]


class ProjectCreate(Input):
    name: Name
    description: Body | None = None


class ProjectUpdate(ProjectCreate):
    archived: bool = False


class LabelInput(Input):
    name: LabelName


class ProjectView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    archived_at: str | None


class LabelView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class TaskFields(Input):
    priority: Priority = Priority.P2
    description: Body | None = None
    project_id: Id | None = None
    requester: Person | None = None
    assignee: Person | None = None
    waiting_for: Person | None = None
    blocked_reason: Reason | None = None
    due_at: Temporal | None = None
    planned_at: Temporal | None = None
    follow_up_at: Temporal | None = None
    estimated_minutes: Annotated[int, Field(gt=0, le=525600)] | None = None
    actual_minutes: Annotated[int, Field(ge=0, le=525600)] | None = None
    label_ids: list[Id] = Field(default_factory=list, max_length=100)
    dependency_ids: list[Id] = Field(default_factory=list, max_length=100)

    @field_validator("label_ids", "dependency_ids")
    @classmethod
    def unique_ids(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise ValueError("Gli identificatori devono essere distinti")
        return value


class TaskCreate(TaskFields):
    title: Title


class Versioned(Input):
    version: Id


class TaskPatch(TaskFields, Versioned):
    title: Title | None = None

    @field_validator("title")
    @classmethod
    def title_cannot_be_null(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Il titolo è obbligatorio")
        return value


class NoteImport(Input):
    title: Title
    note: Body
    project_id: Id | None = None
    priority: Priority = Priority.P2


class NoteAdd(Versioned):
    note: Body


class Transition(Versioned):
    status: TaskStatus
    blocked_reason: Reason | None = None


class TaskChoice(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status: TaskStatus


class TaskView(TaskChoice):
    priority: Priority
    project: ProjectView | None
    labels: list[LabelView]
    due_at: Temporal | None
    planned_at: Temporal | None
    follow_up_at: Temporal | None
    waiting_for: str | None
    blocked_reason: str | None
    updated_at: str
    version: int


class EventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    change_summary: str
    actor: str
    timestamp: str
    note: str | None


class TaskSourceView(BaseModel):
    kind: str
    native_url: str | None = None
    reference: str
    subject: str
    revision: int
    relation: str


class TaskDetail(TaskView):
    description: str | None
    requester: str | None
    assignee: str | None
    estimated_minutes: int | None
    actual_minutes: int | None
    created_at: str
    completed_at: str | None
    dependencies: list[TaskChoice]
    events: list[EventView]
    transitions: list[TaskStatus]
    sources: list[TaskSourceView]


class TaskPage(BaseModel):
    items: list[TaskView]
    total: int


class DashboardView(BaseModel):
    timezone: str
    today: date
    counts: dict[TaskStatus, int]
    overdue: int
    due_today: int
    focus: list[TaskView]
    waiting: list[TaskView]
    follow_ups: list[TaskView]
