"""Request / response models. Enum-like fields are validated here AND by PostgreSQL ENUM types / CHECK constraints."""
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

TaskStatus = Literal["backlog", "todo", "in_progress", "review", "completed", "blocked"]
Priority = Literal["low", "medium", "high", "critical"]
BugStatus = Literal["reported", "triaged", "in_progress", "resolved", "closed"]
ProjectStatus = Literal["planning", "active", "on_hold", "completed", "archived"]
Tier = Literal["standard", "premium", "enterprise"]
Department = Literal["engineering", "design", "qa", "devops", "admin", "leadership"]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)
    totp_code: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    username: str
    role: str
    mfa_required: bool = False
    full_name: Optional[str] = None
    designation: Optional[str] = None
    employee_id: Optional[int] = None
    client_id: Optional[int] = None
    expires_at: Optional[datetime] = None


class MFAVerifyRequest(BaseModel):
    code: str


class ProjectCreate(BaseModel):
    client_id: int
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=150)
    description: Optional[str] = None
    status: ProjectStatus = "active"
    budget_allocated: float = Field(0.0, ge=0)
    start_date: Optional[date] = None
    target_end_date: Optional[date] = None


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[ProjectStatus] = None
    budget_allocated: Optional[float] = Field(None, ge=0)
    target_end_date: Optional[date] = None


class ProjectAssignmentCreate(BaseModel):
    employee_id: int
    role_in_project: str = "developer"
    allocation_percentage: int = Field(50, ge=1, le=100)


class TaskCreate(BaseModel):
    project_id: int
    title: str = Field(min_length=2, max_length=200)
    description: Optional[str] = None
    priority: Priority = "medium"
    status: TaskStatus = "todo"
    estimated_hours: float = Field(4.0, gt=0)
    sprint_number: int = Field(1, ge=1)
    deadline: datetime
    assigned_to: Optional[int] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[Priority] = None
    status: Optional[TaskStatus] = None
    assigned_to: Optional[int] = None
    estimated_hours: Optional[float] = Field(None, gt=0)
    sprint_number: Optional[int] = Field(None, ge=1)
    deadline: Optional[datetime] = None


class TaskStatusUpdate(BaseModel):
    status: TaskStatus
    notes: Optional[str] = None


class DependencyCreate(BaseModel):
    depends_on_task_id: int


class ClientCreate(BaseModel):
    company_name: str = Field(min_length=2, max_length=150)
    industry: str = Field(min_length=2, max_length=100)
    contact_email: str = Field(min_length=5, max_length=255)
    contact_phone: Optional[str] = None
    billing_tier: Tier = "standard"
    sla_response_hours: int = Field(8, ge=1)


class ClientUpdate(BaseModel):
    company_name: Optional[str] = None
    industry: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    billing_tier: Optional[Tier] = None
    sla_response_hours: Optional[int] = Field(None, ge=1)


class ClientInteractionCreate(BaseModel):
    channel: Literal["meeting", "call", "email", "review", "support"] = "email"
    subject: str = Field(min_length=2, max_length=255)
    notes: Optional[str] = None
    sentiment_score: Optional[float] = Field(None, ge=-1, le=1)


class ClientMergeRequest(BaseModel):
    primary_client_id: int
    duplicate_client_id: int


class EmployeeCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    work_email: str = Field(min_length=5, max_length=255)
    designation: str = Field(min_length=2, max_length=100)
    department: Department = "engineering"
    hourly_rate: float = Field(50.0, gt=0)
    weekly_capacity_hours: float = Field(40.0, gt=0, le=80)


class EmployeeUpdate(BaseModel):
    full_name: Optional[str] = None
    work_email: Optional[str] = None
    designation: Optional[str] = None
    department: Optional[Department] = None
    hourly_rate: Optional[float] = Field(None, gt=0)
    weekly_capacity_hours: Optional[float] = Field(None, gt=0, le=80)
    is_active: Optional[bool] = None


class EmployeeSkillAssign(BaseModel):
    skill_id: int
    competency_level: int = Field(3, ge=1, le=5)
    years_experience: float = Field(2.0, ge=0)


class BugCreate(BaseModel):
    project_id: int
    title: str = Field(min_length=3, max_length=255)
    severity: Priority = "medium"
    status: BugStatus = "reported"
    steps_to_reproduce: Optional[str] = None
    task_id: Optional[int] = None
    assigned_to: Optional[int] = None
    github_issue_id: Optional[int] = None


class BugUpdate(BaseModel):
    title: Optional[str] = None
    severity: Optional[Priority] = None
    status: Optional[BugStatus] = None
    steps_to_reproduce: Optional[str] = None
    resolution_notes: Optional[str] = None
    assigned_to: Optional[int] = None


class BugStatusUpdate(BaseModel):
    status: BugStatus
    resolution_notes: Optional[str] = None


class TimeLogCreate(BaseModel):
    task_id: int
    employee_id: Optional[int] = None
    log_date: Optional[date] = None
    logged_date: Optional[date] = None          # alias used by the web UI
    hours_spent: float = Field(gt=0, le=24)
    description: Optional[str] = None
    work_summary: Optional[str] = None          # alias used by the web UI
    is_billable: bool = True


class SmartAssignRequest(BaseModel):
    task_id: int


class WorkSessionStart(BaseModel):
    employee_id: Optional[int] = None
    task_id: Optional[int] = None


class WorkSessionStop(BaseModel):
    session_id: int


class Heartbeat(BaseModel):
    session_id: int
    process_name: str = Field(min_length=1, max_length=120)
    window_title: str = Field("", max_length=255)
    duration_seconds: int = Field(30, ge=1, le=3600)
    employee_id: Optional[int] = None


class TamperRequest(BaseModel):
    audit_id: int


class SqlConsoleRequest(BaseModel):
    query: str = Field(min_length=6, max_length=4000)


class GeminiQueryRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=1000)
