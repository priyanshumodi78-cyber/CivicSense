import { apiClient } from '@/api/client';
import type {
  CivicIssue,
  GovernmentAuthority,
  GovernmentDepartment,
  ImageUploadResponse,
  IssueAssignment,
  IssueCategory,
  IssueCreatePayload,
  IssueSeverity,
  IssueStatus,
  IssueUpdatePayload,
  NotificationItem,
  OfficialMembership,
  PaginatedResponse,
} from '@/types/api';

export interface IssueListParams {
  page?: number;
  page_size?: number;
  category_id?: number;
  severity?: IssueSeverity;
  status?: IssueStatus;
}

export const categoriesApi = {
  async list(): Promise<IssueCategory[]> {
    const { data } = await apiClient.get<IssueCategory[]>('/categories');
    return data;
  },
};

export const uploadsApi = {
  async uploadImage(
    file: File,
    onProgress?: (percent: number) => void,
  ): Promise<ImageUploadResponse> {
    const formData = new FormData();
    formData.append('file', file);
    const { data } = await apiClient.post<ImageUploadResponse>(
      '/uploads/images',
      formData,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (evt) => {
          if (onProgress && evt.total) {
            onProgress(Math.round((evt.loaded * 100) / evt.total));
          }
        },
      },
    );
    return data;
  },
};

export const issuesApi = {
  async create(
    payload: IssueCreatePayload,
    idempotencyKey?: string,
  ): Promise<CivicIssue> {
    const { data } = await apiClient.post<CivicIssue>('/issues/', payload, {
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
    });
    return data;
  },

  async list(params: IssueListParams = {}): Promise<PaginatedResponse<CivicIssue>> {
    const { data } = await apiClient.get<PaginatedResponse<CivicIssue>>('/issues/', { params });
    return data;
  },

  async listMy(params: IssueListParams = {}): Promise<PaginatedResponse<CivicIssue>> {
    const { data } = await apiClient.get<PaginatedResponse<CivicIssue>>('/issues/my', { params });
    return data;
  },

  async getById(issueId: string): Promise<CivicIssue> {
    const { data } = await apiClient.get<CivicIssue>(`/issues/${issueId}`);
    return data;
  },

  async update(issueId: string, payload: IssueUpdatePayload): Promise<CivicIssue> {
    const { data } = await apiClient.patch<CivicIssue>(`/issues/${issueId}`, payload);
    return data;
  },
};

export const governmentApi = {
  async listAuthorities(): Promise<GovernmentAuthority[]> {
    const { data } = await apiClient.get<GovernmentAuthority[]>('/government/authorities');
    return data;
  },

  async listDepartments(authorityId?: string): Promise<GovernmentDepartment[]> {
    const { data } = await apiClient.get<GovernmentDepartment[]>('/government/departments', {
      params: authorityId ? { authority_id: authorityId } : undefined,
    });
    return data;
  },

  async listOfficials(authorityId?: string): Promise<OfficialMembership[]> {
    const { data } = await apiClient.get<OfficialMembership[]>('/government/officials', {
      params: authorityId ? { authority_id: authorityId } : undefined,
    });
    return data;
  },

  async listAssignments(
    params: IssueListParams = {},
  ): Promise<PaginatedResponse<CivicIssue>> {
    const { data } = await apiClient.get<PaginatedResponse<CivicIssue>>(
      '/government/assignments',
      { params },
    );
    return data;
  },

  async getIssueAssignmentHistory(issueId: string): Promise<IssueAssignment[]> {
    const { data } = await apiClient.get<IssueAssignment[]>(
      `/government/assignments/issue/${issueId}/history`,
    );
    return data;
  },

  async assignIssue(payload: {
    issue_id: string;
    authority_id: string;
    department_id?: string | null;
    assigned_to_user_id?: string | null;
    remarks?: string;
    is_internal?: boolean;
  }): Promise<IssueAssignment> {
    const { data } = await apiClient.post<IssueAssignment>('/government/assignments', payload);
    return data;
  },
};

export const notificationsApi = {
  async list(unreadOnly = false): Promise<NotificationItem[]> {
    const { data } = await apiClient.get<NotificationItem[]>('/notifications', {
      params: { unread_only: unreadOnly, limit: 100 },
    });
    return data;
  },

  async markRead(notificationId: string): Promise<NotificationItem> {
    const { data } = await apiClient.patch<NotificationItem>(
      `/notifications/${notificationId}/read`,
    );
    return data;
  },

  async markAllRead(): Promise<{ updated_count: number }> {
    const { data } = await apiClient.patch<{ updated_count: number }>(
      '/notifications/read-all',
    );
    return data;
  },
};
