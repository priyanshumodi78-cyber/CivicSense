export type UserRole =
  | 'citizen'
  | 'admin'
  | 'government_official'
  | 'department_admin'
  | 'authority_admin'
  | 'super_admin';

export type PortalType = 'citizen' | 'government';

export type IssueSeverity = 'low' | 'medium' | 'high' | 'critical';

export type IssueStatus = 'reported' | 'verified' | 'in_progress' | 'resolved' | 'rejected';

export type AssignmentStatus =
  | 'unassigned'
  | 'needs_manual_review'
  | 'jurisdiction_identified'
  | 'authority_assigned'
  | 'department_assigned'
  | 'official_assigned'
  | 'reassigned'
  | 'in_progress'
  | 'resolved'
  | 'rejected';

export type NotificationType =
  | 'issue_assigned_authority'
  | 'issue_assigned_department'
  | 'issue_assigned_official'
  | 'issue_reassigned'
  | 'issue_status_changed'
  | 'issue_resolved'
  | 'issue_rejected';

export interface ApiErrorPayload {
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface User {
  id: string;
  full_name: string;
  email: string;
  phone_number: string | null;
  role: UserRole;
  is_active: boolean;
  is_verified: boolean;
  official_verified: boolean;
  created_at: string;
  updated_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  portal: PortalType;
  user: User;
}

export interface IssueCategory {
  id: number;
  name: string;
  description: string | null;
  is_active: boolean;
}

export interface AssignedAuthoritySummary {
  id: string;
  name: string;
  authority_type: string;
  state: string;
  district: string | null;
}

export interface AssignedDepartmentSummary {
  id: string;
  name: string;
  department_code: string;
}

export interface IssueStatusHistory {
  id: string;
  issue_id: string;
  old_status: IssueStatus | null;
  new_status: IssueStatus;
  changed_by: string;
  remarks: string | null;
  is_internal: boolean;
  created_at: string;
}

export interface CivicIssue {
  id: string;
  citizen_id: string;
  category_id: number;
  category_name: string | null;
  title: string;
  description: string;
  image_url: string | null;
  latitude: number;
  longitude: number;
  address: string | null;
  severity: IssueSeverity;
  status: IssueStatus;
  assignment_status: AssignmentStatus;
  assigned_authority: AssignedAuthoritySummary | null;
  assigned_department: AssignedDepartmentSummary | null;
  ai_confidence: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  status_history: IssueStatusHistory[];
}

export interface IssueCreatePayload {
  category_id: number;
  title: string;
  description: string;
  latitude: number;
  longitude: number;
  address?: string;
  image_url?: string;
  severity: IssueSeverity;
}

export interface IssueUpdatePayload {
  category_id?: number;
  title?: string;
  description?: string;
  address?: string;
  image_url?: string;
  severity?: IssueSeverity;
  status?: IssueStatus;
  remarks?: string;
  is_internal?: boolean;
}

export interface ImageUploadResponse {
  filename: string;
  url: string;
  content_type: string;
  size_bytes: number;
}

export interface GovernmentAuthority {
  id: string;
  name: string;
  authority_type: string;
  parent_authority_id: string | null;
  official_code: string | null;
  state: string;
  district: string | null;
  address: string | null;
  contact_email: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface GovernmentDepartment {
  id: string;
  authority_id: string;
  name: string;
  department_code: string;
  description: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface OfficialMembership {
  id: string;
  user_id: string;
  authority_id: string;
  department_id: string | null;
  designation: string;
  is_verified: boolean;
  is_active: boolean;
  user_full_name: string | null;
  user_email: string | null;
  user_role: UserRole | null;
  official_verified: boolean | null;
  created_at: string;
  updated_at: string;
}

export interface IssueAssignment {
  id: string;
  issue_id: string;
  authority_id: string;
  department_id: string | null;
  assigned_to_user_id: string | null;
  assigned_by_user_id: string | null;
  assignment_status: AssignmentStatus;
  is_current: boolean;
  is_internal: boolean;
  remarks: string | null;
  assigned_at: string;
  completed_at: string | null;
}

export interface NotificationItem {
  id: string;
  recipient_user_id: string;
  issue_id: string | null;
  notification_type: NotificationType;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
  read_at: string | null;
}

export interface HealthResponse {
  status: string;
  service: string;
  environment: string;
}

export const GOVERNMENT_ROLES: ReadonlySet<UserRole> = new Set([
  'admin',
  'government_official',
  'department_admin',
  'authority_admin',
  'super_admin',
]);

export function isGovernmentRole(role: UserRole): boolean {
  return GOVERNMENT_ROLES.has(role);
}
