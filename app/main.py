from fastapi import FastAPI, Depends, HTTPException, status, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm

from sqlmodel import Session
from .database import get_db, create_db_and_tables, engine

from typing import Optional, List
from uuid import UUID
import logging

from .models import User, Task, Role, TaskStatus, TaskPriority
from .schemas import (
    UserResponse, UserCreateRequest, UserUpdateRequest,
    TaskResponse, TaskCreateRequest, TaskUpdateRequest,
    Token
)
from .auth import create_access_token, verify_password
from .dependencies import get_current_user, require_admin
from .crud import (
    create_user, get_user_by_id, get_user_by_email, get_users,
    update_user, delete_user, create_task, get_task_by_id,
    get_tasks, update_task, delete_task, create_initial_data
)
from .config import settings

# Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# FastAPI app
app = FastAPI(
    title="Task Management API",
    description="Task management system with JWT authentication",
    version="1.0.0",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup
@app.on_event("startup")
def on_startup():
    create_db_and_tables()
    with Session(engine) as session:
        create_initial_data(session)
        session.commit()
    logger.info("Application started successfully")


# Health
@app.get("/")
async def root():
    return {"message": "Task Management API is running"}


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


# ===================== AUTH =====================

@app.post("/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    user_data: UserCreateRequest,
    db: Session = Depends(get_db)
):
    try:
        from .models import UserCreate
        return create_user(db, UserCreate(
            email=user_data.email,
            password=user_data.password,
            role_id=user_data.role_id
        ))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/auth/login", response_model=Token)
async def login_user(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    user = get_user_by_email(db, form_data.username)

    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(
        data={"sub": str(user.id), "email": user.email}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }

# ===================== TASKS =====================

@app.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_new_task(
    task_data: TaskCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return create_task(db, task_data, current_user.id)


@app.get("/tasks", response_model=List[TaskResponse])
async def list_user_tasks(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    status: Optional[str] = None,
    priority: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    task_status = TaskStatus(status) if status else None
    task_priority = TaskPriority(priority) if priority else None

    return get_tasks(
        db=db,
        user_id=current_user.id,
        skip=skip,
        limit=limit,
        status=task_status,
        priority=task_priority
    )


@app.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_single_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    task = get_task_by_id(db, task_id)
    if not task or task.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.put("/tasks/{task_id}", response_model=TaskResponse)
async def update_task_endpoint(
    task_id: UUID,
    task_data: TaskUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    task = update_task(db, task_id, task_data, current_user.id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task_endpoint(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not delete_task(db, task_id, current_user.id):
        raise HTTPException(status_code=404, detail="Task not found")


# ===================== USERS (ADMIN) =====================

@app.post("/users", response_model=UserResponse)
async def create_user_endpoint(
    user_data: UserCreateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    from .models import UserCreate
    return create_user(db, UserCreate(**user_data.dict()))


@app.get("/users", response_model=List[UserResponse])
async def list_users_endpoint(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    return get_users(db)


@app.get("/users/{user_id}", response_model=UserResponse)
async def get_single_user(
    user_id: UUID,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    user = get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@app.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_endpoint(
    user_id: UUID,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    if not delete_user(db, user_id):
        raise HTTPException(status_code=404, detail="User not found")