from sqlmodel import SQLModel, Field, Relationship
from typing import Optional, List
from uuid import UUID, uuid4
from datetime import datetime
from enum import Enum


class TaskStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class TaskPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# ✅ LINK TABLE MUST COME FIRST
class RoleHasPermission(SQLModel, table=True):
    role_id: UUID = Field(foreign_key="role.id", primary_key=True)
    permission_id: UUID = Field(foreign_key="permission.id", primary_key=True)


class PermissionBase(SQLModel):
    name: str = Field(unique=True, index=True)


class Permission(PermissionBase, table=True):
    id: Optional[UUID] = Field(default_factory=uuid4, primary_key=True)

    roles: List["Role"] = Relationship(
        back_populates="permissions",
        link_model=RoleHasPermission
    )


class RoleBase(SQLModel):
    name: str = Field(unique=True, index=True)


class Role(RoleBase, table=True):
    id: Optional[UUID] = Field(default_factory=uuid4, primary_key=True)

    permissions: List[Permission] = Relationship(
        back_populates="roles",
        link_model=RoleHasPermission
    )
    users: List["User"] = Relationship(back_populates="role")


class UserBase(SQLModel):
    email: str = Field(unique=True, index=True)
    role_id: Optional[UUID] = Field(default=None, foreign_key="role.id")


class User(UserBase, table=True):
    id: Optional[UUID] = Field(default_factory=uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime = Field(default_factory=datetime.utcnow)

    role: Optional[Role] = Relationship(back_populates="users")
    tasks: List["Task"] = Relationship(back_populates="owner")


class UserCreate(SQLModel):
    email: str
    password: str
    role_id: Optional[UUID] = None


class TaskBase(SQLModel):
    title: str
    description: Optional[str] = None
    status: TaskStatus = Field(default=TaskStatus.PENDING)
    priority: TaskPriority = Field(default=TaskPriority.MEDIUM)
    owner_id: UUID = Field(foreign_key="user.id")


class Task(TaskBase, table=True):
    id: Optional[UUID] = Field(default_factory=uuid4, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    owner: User = Relationship(back_populates="tasks")


class TaskCreate(SQLModel):
    title: str
    description: Optional[str] = None
    status: TaskStatus = TaskStatus.PENDING
    priority: TaskPriority = TaskPriority.MEDIUM


class TaskUpdate(SQLModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[TaskStatus] = None
    priority: Optional[TaskPriority] = None
