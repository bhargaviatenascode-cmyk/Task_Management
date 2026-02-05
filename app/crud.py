from sqlmodel import Session, select
from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime

from .models import User, Task, Role, Permission, TaskCreate, TaskUpdate, UserCreate, TaskStatus, TaskPriority
from .auth import get_password_hash


# User CRUD operations
def create_user(db: Session, user_data: UserCreate) -> User:
    """Create a new user"""
    # Check if user already exists
    existing_user = db.exec(
        select(User).where(User.email == user_data.email)
    ).first()
    
    if existing_user:
        raise ValueError("User with this email already exists")
    
    # Create new user
    db_user = User(
        email=user_data.email,
        hashed_password=get_password_hash(user_data.password),
        role_id=user_data.role_id
    )
    
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


def get_user_by_id(db: Session, user_id: UUID) -> Optional[User]:
    """Get user by ID"""
    return db.get(User, user_id)


def get_user_by_email(db: Session, email: str) -> Optional[User]:
    """Get user by email"""
    return db.exec(select(User).where(User.email == email)).first()


def get_users(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    role: Optional[str] = None,
    email: Optional[str] = None
) -> List[User]:
    """Get users with filtering"""
    query = select(User)
    
    if role:
        query = query.join(Role).where(Role.name == role)
    
    if email:
        query = query.where(User.email.contains(email))
    
    query = query.offset(skip).limit(limit)
    return db.exec(query).all()


def update_user(
    db: Session,
    user_id: UUID,
    user_data: Dict[str, Any]
) -> Optional[User]:
    """Update a user"""
    db_user = get_user_by_id(db, user_id)
    if not db_user:
        return None
    
    for key, value in user_data.items():
        if value is not None:
            setattr(db_user, key, value)
    
    db.commit()
    db.refresh(db_user)
    return db_user


def delete_user(db: Session, user_id: UUID) -> bool:
    """Delete a user"""
    db_user = get_user_by_id(db, user_id)
    if not db_user:
        return False
    
    db.delete(db_user)
    db.commit()
    return True


# Task CRUD operations
def create_task(db: Session, task_data: TaskCreate, owner_id: UUID) -> Task:
    """Create a new task"""
    db_task = Task(**task_data.dict(), owner_id=owner_id)
    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    return db_task


def get_task_by_id(db: Session, task_id: UUID) -> Optional[Task]:
    """Get task by ID"""
    return db.get(Task, task_id)


def get_tasks(
    db: Session,
    user_id: UUID,
    skip: int = 0,
    limit: int = 100,
    status: Optional[TaskStatus] = None,
    priority: Optional[TaskPriority] = None,
    title: Optional[str] = None
) -> List[Task]:
    """Get tasks with filtering and pagination"""
    query = select(Task).where(Task.owner_id == user_id)
    
    # Apply filters
    if status:
        query = query.where(Task.status == status)
    
    if priority:
        query = query.where(Task.priority == priority)
    
    if title:
        query = query.where(Task.title.contains(title))
    
    # Apply pagination and ordering
    query = query.order_by(Task.created_at.desc()).offset(skip).limit(limit)
    
    return db.exec(query).all()


def update_task(
    db: Session,
    task_id: UUID,
    task_data: TaskUpdate,
    user_id: UUID
) -> Optional[Task]:
    """Update a task"""
    db_task = get_task_by_id(db, task_id)
    
    if not db_task:
        return None
    
    # Check ownership
    if db_task.owner_id != user_id:
        raise PermissionError("Not authorized to update this task")
    
    # Update task
    update_data = task_data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_task, key, value)
    
    db_task.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(db_task)
    return db_task


def delete_task(db: Session, task_id: UUID, user_id: UUID) -> bool:
    """Delete a task"""
    db_task = get_task_by_id(db, task_id)
    
    if not db_task:
        return False
    
    # Check ownership
    if db_task.owner_id != user_id:
        raise PermissionError("Not authorized to delete this task")
    
    db.delete(db_task)
    db.commit()
    return True


# Role and Permission CRUD
def create_initial_data(db: Session):
    """Create initial roles and permissions"""
    # Create permissions
    permissions = ["create_task", "read_task", "update_task", "delete_task",
                   "create_user", "read_user", "update_user", "delete_user"]
    
    for perm_name in permissions:
        existing = db.exec(select(Permission).where(Permission.name == perm_name)).first()
        if not existing:
            permission = Permission(name=perm_name)
            db.add(permission)
    
    db.commit()
    
    # Create roles with their permissions
    roles_data = {
        "admin": permissions,  # Admin gets all permissions
        "manager": ["create_task", "read_task", "update_task", "delete_task", "read_user"],
        "user": ["create_task", "read_task", "update_task", "delete_task"]
    }
    
    for role_name, role_perms in roles_data.items():
        existing_role = db.exec(select(Role).where(Role.name == role_name)).first()
        if not existing_role:
            role = Role(name=role_name)
            db.add(role)
            db.commit()
            db.refresh(role)
            
            # Assign permissions
            for perm_name in role_perms:
                permission = db.exec(select(Permission).where(Permission.name == perm_name)).first()
                if permission:
                    role.permissions.append(permission)
            
            db.commit()