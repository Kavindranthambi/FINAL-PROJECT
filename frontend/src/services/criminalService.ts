import { api } from './api';
import {
  Criminal,
  CriminalPaginatedResponse,
  CriminalStats,
  CriminalFilterParams,
  CrimeCategory,
  CriminalImage,
  ImageType
} from '../types';

export const criminalService = {
  getCriminals: async (params?: CriminalFilterParams): Promise<CriminalPaginatedResponse> => {
    const response = await api.get<CriminalPaginatedResponse>('/criminals', { params });
    return response.data;
  },

  getCriminalById: async (id: number): Promise<Criminal> => {
    const response = await api.get<Criminal>(`/criminals/${id}`);
    return response.data;
  },

  createCriminal: async (data: Partial<Criminal>): Promise<Criminal> => {
    const response = await api.post<Criminal>('/criminals', data);
    return response.data;
  },

  updateCriminal: async (id: number, data: Partial<Criminal>): Promise<Criminal> => {
    const response = await api.put<Criminal>(`/criminals/${id}`, data);
    return response.data;
  },

  deleteCriminal: async (id: number): Promise<{ success: boolean; message: string }> => {
    const response = await api.delete<{ success: boolean; message: string }>(`/criminals/${id}`);
    return response.data;
  },

  uploadImage: async (criminalId: number, file: File, imageType: ImageType): Promise<CriminalImage> => {
    const formData = new FormData();
    formData.append('criminal_id', criminalId.toString());
    formData.append('image_type', imageType);
    formData.append('file', file);

    const response = await api.post<CriminalImage>('/criminals/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },

  deleteImage: async (imageId: number): Promise<{ success: boolean; message: string }> => {
    const response = await api.delete<{ success: boolean; message: string }>(`/criminals/image/${imageId}`);
    return response.data;
  },

  getStatistics: async (): Promise<CriminalStats> => {
    const response = await api.get<CriminalStats>('/criminals/statistics');
    return response.data;
  },

  performBulkAction: async (
    ids: number[],
    action: 'delete' | 'update_status',
    statusValue?: string
  ): Promise<{ success: boolean; message: string }> => {
    const response = await api.post<{ success: boolean; message: string }>('/criminals/bulk', {
      ids,
      action,
      status_value: statusValue,
    });
    return response.data;
  },

  getCategories: async (): Promise<CrimeCategory[]> => {
    const response = await api.get<CrimeCategory[]>('/categories');
    return response.data;
  },

  createCategory: async (category_name: string, description?: string): Promise<CrimeCategory> => {
    const response = await api.post<CrimeCategory>('/categories', { category_name, description });
    return response.data;
  },

  deleteCategory: async (id: number): Promise<{ success: boolean; message: string }> => {
    const response = await api.delete<{ success: boolean; message: string }>(`/categories/${id}`);
    return response.data;
  },
};
