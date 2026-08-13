import { api } from './api';
import { DashboardStats, RecentActivityItem } from '../types';

export const dashboardService = {
  getDashboardStats: async (): Promise<DashboardStats> => {
    const response = await api.get<DashboardStats>('/dashboard');
    return response.data;
  },

  getActivityLogs: async (limit: number = 20): Promise<RecentActivityItem[]> => {
    const response = await api.get<RecentActivityItem[]>(`/dashboard/activity?limit=${limit}`);
    return response.data;
  },
};
