from enum import StrEnum


class TaskStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    WAITING = "waiting"
    DONE = "done"
    CANCELLED = "cancelled"


class Priority(StrEnum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"


OPEN_STATUSES = (TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.WAITING)

TRANSITIONS = {
    TaskStatus.TODO: (TaskStatus.IN_PROGRESS, TaskStatus.WAITING, TaskStatus.CANCELLED),
    TaskStatus.IN_PROGRESS: (
        TaskStatus.WAITING,
        TaskStatus.DONE,
        TaskStatus.TODO,
        TaskStatus.CANCELLED,
    ),
    TaskStatus.WAITING: (
        TaskStatus.IN_PROGRESS,
        TaskStatus.DONE,
        TaskStatus.TODO,
        TaskStatus.CANCELLED,
    ),
    TaskStatus.DONE: (TaskStatus.TODO,),
    TaskStatus.CANCELLED: (TaskStatus.TODO,),
}


STATUS_LABELS = {
    TaskStatus.TODO: "Da fare",
    TaskStatus.IN_PROGRESS: "In corso",
    TaskStatus.WAITING: "In attesa",
    TaskStatus.DONE: "Completata",
    TaskStatus.CANCELLED: "Annullata",
}
