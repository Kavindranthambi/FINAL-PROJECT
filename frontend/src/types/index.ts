export type UserRole = 'Super Admin' | 'Admin' | 'Investigator';

export interface User {
  id: number;
  username: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AuthState {
  user: User | null;
  token: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
}

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface DashboardCard {
  key: string;
  title: string;
  value: number;
  unit?: string;
  trend: string;
  trend_type: 'up' | 'down' | 'neutral' | 'warning';
  description: string;
  icon: string;
}

export interface RecentActivityItem {
  id: number;
  user: string;
  role: UserRole | string;
  action: string;
  module: string;
  timestamp: string;
  status: 'success' | 'warning' | 'info' | 'danger';
}

export interface DashboardStats {
  cards: DashboardCard[];
  chart_data: {
    weekly_alerts: Array<{
      day: string;
      alerts: number;
      matches: number;
      cctv_scans: number;
    }>;
    case_distribution: Array<{
      name: string;
      value: number;
      color: string;
    }>;
  };
  recent_activities: RecentActivityItem[];
}

export interface NotificationItem {
  id: string;
  title: string;
  message: string;
  timestamp: string;
  unread: boolean;
  type: 'alert' | 'system' | 'case';
}

// --- Sprint 2 Criminal Database Management Types ---
export type DangerLevel = 'Low' | 'Medium' | 'High' | 'Extreme';
export type ArrestStatus = 'WANTED' | 'ARRESTED' | 'IN_CUSTODY' | 'ON_BAIL' | 'DECEASED';
export type ImageType = 'front' | 'left_profile' | 'right_profile' | 'additional';

export interface CrimeCategory {
  id: number;
  category_name: string;
  description?: string;
  created_at: string;
}

export interface CriminalImage {
  id: number;
  criminal_id: number;
  image_path: string;
  image_type: ImageType;
  uploaded_at: string;
}

export interface Criminal {
  id: number;
  criminal_code: string;
  first_name: string;
  last_name: string;
  full_name: string;
  alias?: string;
  gender: string;
  dob?: string;
  age?: number;
  nationality: string;
  phone?: string;
  email?: string;
  address?: string;
  city?: string;
  state?: string;
  country?: string;
  
  height?: string;
  weight?: string;
  eye_color?: string;
  hair_color?: string;
  facial_marks?: string;
  tattoo?: string;

  danger_level: DangerLevel;
  crime_category_id?: number;
  category_name: string;
  crime_description?: string;
  arrest_status: ArrestStatus;
  last_seen?: string;
  last_seen_location?: string;
  notes?: string;

  created_by?: number;
  created_at: string;
  updated_at: string;

  images: CriminalImage[];
}

export interface CriminalPaginatedResponse {
  items: Criminal[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface CategoryStat {
  category_name: string;
  count: number;
}

export interface CriminalStats {
  total_criminals: number;
  most_wanted: number;
  arrested: number;
  active_cases: number;
  recently_added: number;
  crimes_by_category: CategoryStat[];
}

export interface CriminalFilterParams {
  query?: string;
  danger_level?: string;
  crime_category_id?: number;
  arrest_status?: string;
  gender?: string;
  city?: string;
  nationality?: string;
  min_age?: number;
  max_age?: number;
  sort_by?: string;
  sort_order?: 'asc' | 'desc';
  page?: number;
  size?: number;
}

