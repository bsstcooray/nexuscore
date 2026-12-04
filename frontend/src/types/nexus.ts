export type UserRole = "ceo_admin" | "project_manager" | "developer_qa" | "client";

export type ParticleTheme = "mesh" | "nasa" | "snow";

export type ViewId =
  | "view-overview"
  | "view-projects"
  | "view-clients"
  | "view-bugs"
  | "view-time-tracking"
  | "view-smart-assign"
  | "view-github-sync"
  | "view-reports"
  | "view-telemetry"
  | "view-security-audit"
  | "view-backup-admin"
  | "view-database";

export interface UserSession {
  access_token: string;
  token_type: string;
  username: string;
  full_name: string;
  role: UserRole;
  employee_id?: number | null;
}

export interface HealthResponse {
  status: string;
  system: string;
  organization: string;
  version: string;
  database: {
    engine: string;
    dialect: string;
    status: string;
    row_level_security: boolean;
    materialized_views: boolean;
  };
}

export interface ClientRecord {
  client_id: number;
  code?: string;
  company_name?: string;
  name?: string;
  industry?: string;
  billing_tier?: string;
  tier?: string;
  contact_email?: string;
  contact_phone?: string;
  country?: string;
  sla_response_hours?: number | null;
  contract_budget?: number | null;
  active_projects_count?: number;
}

export interface DuplicateClientPair {
  client_1_id: number;
  client_1_name: string;
  client_2_id: number;
  client_2_name: string;
  similarity_score: number;
}

export interface ProjectRecord {
  project_id: number;
  code: string;
  name: string;
  client_name?: string;
  status: string;
  health_score: number;
  risk_level?: string;
  budget_allocated?: number | null;
  budget_spent?: number | null;
  start_date?: string | null;
  target_end_date?: string | null;
}

export interface TaskRecord {
  task_id: number;
  project_id: number;
  title: string;
  description?: string;
  priority: string;
  status: string;
  estimated_hours: number;
  actual_hours?: number;
  assigned_to?: number | null;
  assignee_name?: string;
  deadline?: string | null;
}

export interface BugRecord {
  bug_id: number;
  project_id: number;
  project_name?: string;
  task_id?: number | null;
  title: string;
  severity: "critical" | "high" | "medium" | "low";
  status: string;
  steps_to_reproduce?: string;
  assigned_to?: number | null;
  assignee_name?: string;
  github_issue_id?: number | null;
  reported_by?: string;
  created_at?: string | null;
}

export interface EmployeeRecord {
  employee_id: number;
  full_name: string;
  work_email?: string;
  designation?: string;
  department?: string;
  weekly_capacity_hours?: number;
  active_workload_hours?: number;
  is_active: boolean;
}

export interface TimeLogRecord {
  log_id: number;
  task_id: number;
  employee_id: number;
  hours_spent: number;
  logged_date: string;
  is_billable: boolean;
  work_summary?: string;
}

export interface CandidateRecord {
  employee_id: number;
  name: string;
  designation?: string;
  department?: string;
  allocated_hours: number;
  weekly_capacity: number;
  skill_match_percentage: number;
  workload_capacity_percentage: number;
  total_score: number;
  top_skill: string;
}

export interface AuditLogRecord {
  audit_id: number;
  table_name: string;
  record_id: number;
  action: string;
  changed_by: string;
  changed_at?: string | null;
  prev_hash: string;
  current_hash: string;
  payload?: unknown;
}

export interface SearchResultItem {
  entity_type: string;
  id: number;
  title: string;
  subtitle: string;
  status?: string;
  date?: string | null;
  detail_url?: string;
}

export interface BackupRecord {
  backup_id: string;
  type: string;
  created_at: string;
  size_mb: number;
  status: string;
  wal_start_lsn: string;
  wal_end_lsn: string;
}
