from fastapi import FastAPI, Depends, HTTPException, status, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session
from .database import get_db, create_db_and_tables, engine

from typing import Optional, List
from uuid import UUID
from datetime import timedelta
import logging

from .models import User, Task, Role, TaskStatus, TaskPriority
from .schemas import (
    UserResponse, UserCreateRequest, UserUpdateRequest,
    TaskResponse, TaskCreateRequest, TaskUpdateRequest,
    Token
)
from .auth import create_access_token, verify_password, get_password_hash
from .dependencies import get_current_user, require_admin
from .crud import (
    create_user, get_user_by_id, get_user_by_email, get_users,
    update_user, delete_user, create_task, get_task_by_id,
    get_tasks, update_task, delete_task, create_initial_data
)
from .config import settings

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="Task Management API",
    description="A comprehensive task management system with JWT authentication",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Startup event
@app.on_event("startup")
def on_startup():
    """Initialize database and create initial data"""
    try:
        create_db_and_tables()
        logger.info("Database tables created successfully")

        # ✅ Create initial roles and permissions safely
        with Session(engine) as session:
            create_initial_data(session)
            session.commit()

        logger.info("Initial data created successfully")

    except Exception as e:
        logger.error(f"Error during startup: {e}")
        raise



# Health check endpoint
@app.get("/")
async def root():
    return {"message": "Task Management API is running"}


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "task-management-api"}


# Authentication endpoints
@app.post("/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    user_data: UserCreateRequest,
    db: Session = Depends(get_db)
):
    """Register a new user"""
    try:
        from .models import UserCreate
        user = create_user(db, UserCreate(
            email=user_data.email,
            password=user_data.password,
            role_id=user_data.role_id
        ))
        return user
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@app.post("/auth/login", response_model=Token)
async def login_user(
    email: str,
    password: str,
    db: Session = Depends(get_db)
):
    """Login and get access token"""
    user = get_user_by_email(db, email)
    
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Create access token
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": str(user.id), "email": user.email},
        expires_delta=access_token_expires
    )
    
    return {"access_token": access_token, "token_type": "bearer"}


# Task endpoints
@app.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_new_task(
    task_data: TaskCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new task"""
    task = create_task(db, task_data, current_user.id)
    return task


@app.get("/tasks", response_model=List[TaskResponse])
async def list_user_tasks(
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(100, ge=1, le=100, description="Number of items to return"),
    status: Optional[str] = Query(None, description="Filter by status"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List user's tasks with filtering and pagination"""
    # Convert string to enum
    task_status = None
    if status:
        try:
            task_status = TaskStatus(status)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status. Must be one of: {[e.value for e in TaskStatus]}"
            )
    
    task_priority = None
    if priority:
        try:
            task_priority = TaskPriority(priority)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid priority. Must be one of: {[e.value for e in TaskPriority]}"
            )
    
    tasks = get_tasks(
        db=db,
        user_id=current_user.id,
        skip=skip,
        limit=limit,
        status=task_status,
        priority=task_priority
    )
    return tasks


@app.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_single_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a single task"""
    task = get_task_by_id(db, task_id)
    
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Check ownership
    if task.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this task"
        )
    
    return task


@app.put("/tasks/{task_id}", response_model=TaskResponse)
async def update_task_endpoint(
    task_id: UUID,
    task_data: TaskUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update a task"""
    try:
        task = update_task(
            db=db,
            task_id=task_id,
            task_data=task_data,
            user_id=current_user.id
        )
        
        if not task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found"
            )
        
        return task
    except PermissionError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e)
        )


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task_endpoint(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a task"""
    try:
        success = delete_task(db, task_id, current_user.id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found"
            )
    except PermissionError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e)
        )


# User endpoints (admin only)
@app.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user_endpoint(
    user_data: UserCreateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Create a new user (admin only)"""
    try:
        from .models import UserCreate
        user = create_user(db, UserCreate(
            email=user_data.email,
            password=user_data.password,
            role_id=user_data.role_id
        ))
        return user
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@app.get("/users", response_model=List[UserResponse])
async def list_users_endpoint(
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(100, ge=1, le=100, description="Number of items to return"),
    role: Optional[str] = Query(None, description="Filter by role name"),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """List users with filtering and pagination (admin only)"""
    users = get_users(db, skip=skip, limit=limit, role=role)
    return users


@app.get("/users/{user_id}", response_model=UserResponse)
async def get_single_user(
    user_id: UUID,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Get a single user (admin only)"""
    user = get_user_by_id(db, user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return user


@app.put("/users/{user_id}", response_model=UserResponse)
async def update_user_endpoint(
    user_id: UUID,
    user_data: UserUpdateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Update a user (admin only)"""
    update_dict = user_data.dict(exclude_unset=True)
    
    user = update_user(db, user_id, update_dict)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return user


@app.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_endpoint(
    user_id: UUID,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Delete a user (admin only)"""
    success = delete_user(db, user_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )


# if __name__ == "__main__":
#     import uvicorn
#     uvicorn.run(app, host="0.0.0.0", port=8000)