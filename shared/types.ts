// Shared TypeScript contracts for frontend & contract verification

export type SystemRole = 'Super Admin' | 'Admin' | 'Investigator';

export interface BaseEntity {
  id: number;
  created_at: string;
  updated_at: string;
}

export interface UserContract extends BaseEntity {
  username: string;
  email: string;
  role: SystemRole;
  is_active: boolean;
}

export interface ActivityLogContract {
  id: number;
  user_id: number;
  username: string;
  action: string;
  details?: string;
  timestamp: string;
}
