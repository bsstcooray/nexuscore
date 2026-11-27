"""
NexusCore Pydantic Validation Schemas
Request and response serializations for all endpoints.
"""

from datetime import datetime, date
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

# Authentication
class LoginRequest(BaseModel):
    username: str
    password: str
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

class MFASetupResponse(BaseModel):
    secret: str
    otpauth_url: str

class MFAVerifyRequest(BaseModel):
    code: str

# Projects & Tasks
class ProjectCreate(BaseModel):
    client_id: int
    code: str
    name: str
    description: Optional[str] = None
    status: str = "active"
    budget_allocated: float = 0.0
    start_date: Optional[date] = None
    target_end_date: Optional[date] = None
    repo_url: Optional[str] = None

class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    budget_allocated: Optional[float] = None
    budget_spent: Optional[float] = None
    health_score: Optional[int] = None
    risk_level: Optional[str] = None
    target_end_date: Optional[date] = None

class ProjectAssignmentCreate(BaseModel):
    employee_id: int
    role_in_project: str = "developer"
    allocation_percentage: float = 50.0

class TaskCreate(BaseModel):
    project_id: int
    title: str
    description: Optional[str] = None
    priority: str = "medium"
    status: str = "todo"
    estimated_hours: float = 4.0
    sprint_number: int = 1
    deadline: datetime
    assigned_to: Optional[int] = None

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    assigned_to: Optional[int] = None
    actual_hours: Optional[float] = None
    estimated_hours: Optional[float] = None
    deadline: Optional[datetime] = None

class TaskStatusUpdate(BaseModel):
    status: str
    notes: Optional[str] = None

# Clients
class ClientCreate(BaseModel):
    company_name: str
    industry: str
    contact_email: str
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    billing_address: Optional[str] = None
    billing_tier: str = "standard"
    sla_response_hours: int = 8

class ClientUpdate(BaseModel):
    company_name: Optional[str] = None
    industry: Optional[str] = None
    contact_email: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    billing_address: Optional[str] = None
    billing_tier: Optional[str] = None
    sla_response_hours: Optional[int] = None
    is_active: Optional[bool] = None

class ClientInteractionCreate(BaseModel):
    channel: str = "email"
    subject: str
    notes: str
    sentiment_score: Optional[float] = 0.5
    next_follow_up: Optional[date] = None

class ClientMergeRequest(BaseModel):
    primary_client_id: int
    duplicate_client_id: int

# Employees
class EmployeeCreate(BaseModel):
    full_name: str
    work_email: str
    designation: str
    department: str = "engineering"
    hourly_rate: float = 50.0
    weekly_capacity_hours: float = 40.0
    phone_number: Optional[str] = None

class EmployeeUpdate(BaseModel):
    full_name: Optional[str] = None
    work_email: Optional[str] = None
    designation: Optional[str] = None
    department: Optional[str] = None
    hourly_rate: Optional[float] = None
    weekly_capacity_hours: Optional[float] = None
    is_active: Optional[bool] = None

class EmployeeSkillAssign(BaseModel):
    skill_id: int
    competency_level: int = 3
    years_experience: float = 2.0

# Bugs
class BugCreate(BaseModel):
    project_id: int
    title: str
    severity: str = "medium"
    status: str = "reported"
    steps_to_reproduce: Optional[str] = None
    task_id: Optional[int] = None
    assigned_to: Optional[int] = None
    github_issue_id: Optional[int] = None

class BugUpdate(BaseModel):
    title: Optional[str] = None
    severity: Optional[str] = None
    status: Optional[str] = None
    steps_to_reproduce: Optional[str] = None
    resolution_notes: Optional[str] = None
    assigned_to: Optional[int] = None
    task_id: Optional[int] = None

# Time Tracking
class TimeLogCreate(BaseModel):
    task_id: int
    employee_id: int
    log_date: Optional[date] = None
    hours_spent: float
    description: Optional[str] = None
    is_billable: bool = True

# Search & Reports
class SearchFilterParams(BaseModel):
    query: Optional[str] = None
    entity: Optional[str] = None  # all, client, project, employee, task, bug
    status: Optional[str] = None
    priority: Optional[str] = None
    department: Optional[str] = None
    sort_by: Optional[str] = "created_at"
    sort_order: Optional[str] = "desc"
    page: int = 1
    page_size: int = 10

# Smart Assignee
class SmartAssignRequest(BaseModel):
    task_id: int
    assigned_by: str = "smart_engine"

class SmartAssignResponse(BaseModel):
    task_id: int
    assigned_employee_id: int
    match_score: float
    message: str

# GitHub Staging
class GitHubWebhookPayload(BaseModel):
    action: str
    issue: Dict[str, Any]
    repository: Optional[Dict[str, Any]] = None

class GitHubSyncRunRequest(BaseModel):
    repo: Optional[str] = None
    dry_run: bool = False

# Telemetry
class WorkSessionStartRequest(BaseModel):
    employee_id: int
    task_id: Optional[int] = None

class WorkSessionStopRequest(BaseModel):
    session_id: int

class ActivityEventBatch(BaseModel):
    session_id: int
    employee_id: int
    events: List[Dict[str, Any]]

# Audit
class TamperSimulateRequest(BaseModel):
    audit_id: int
    tampered_action: str = "UNAUTHORIZED_TAMPER"

# AI
class GeminiQueryRequest(BaseModel):
    prompt: str
    project_id: Optional[int] = None
    context: Optional[str] = "general"
    api_key: Optional[str] = None

class GeminiQueryResponse(BaseModel):
    prompt: str
    generated_sql: Optional[str]
    response_summary: str
    latency_ms: int
    tokens_used: int
    model_version: str
