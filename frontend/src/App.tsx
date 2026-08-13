import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import { Login } from './pages/Login';
import { ForgotPassword } from './pages/ForgotPassword';
import { ResetPassword } from './pages/ResetPassword';
import { Dashboard } from './pages/Dashboard';
import { Profile } from './pages/Profile';
import { Settings } from './pages/Settings';
import { NotFound } from './pages/NotFound';

import { CriminalList } from './pages/criminals/CriminalList';
import { CriminalForm } from './pages/criminals/CriminalForm';
import { CriminalDetails } from './pages/criminals/CriminalDetails';
import { MostWanted } from './pages/criminals/MostWanted';
import { CrimeCategories } from './pages/criminals/CrimeCategories';

import { HistoricalCCTV } from './pages/cctv/HistoricalCCTV';
import { VideoDetails } from './pages/cctv/VideoDetails';
import { FaceSearchPage } from './pages/cctv/FaceSearchPage';
import { CCTVStatistics } from './pages/cctv/CCTVStatistics';

import { DashboardLayout } from './components/layout/DashboardLayout';
import { ProtectedRoute } from './components/common/ProtectedRoute';
import { ModulePlaceholder } from './pages/modules/ModulePlaceholder';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

export const App: React.FC = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          {/* Public Authentication Routes */}
          <Route path="/login" element={<Login />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />

          {/* Protected Enterprise Dashboard Routes */}
          <Route element={<ProtectedRoute />}>
            <Route element={<DashboardLayout />}>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/profile" element={<Profile />} />
              <Route path="/settings" element={<Settings />} />

              {/* Sprint 2 Criminal Database Management Routes */}
              <Route path="/criminal-db" element={<CriminalList />} />
              <Route path="/criminals" element={<CriminalList />} />
              <Route path="/criminals/new" element={<CriminalForm />} />
              <Route path="/criminals/edit/:id" element={<CriminalForm />} />
              <Route path="/criminals/:id" element={<CriminalDetails />} />
              <Route path="/criminals/most-wanted" element={<MostWanted />} />
              <Route path="/criminals/categories" element={<CrimeCategories />} />

              {/* Modular Views */}
              <Route
                path="/witness"
                element={
                  <ModulePlaceholder
                    title="Witness Statements & AI Sketch Module"
                    badge="Witness Module"
                    description="Ingest witness testimonies, cross-reference facial composite sketches, and record automated deposition transcriptions."
                    features={[
                      'AI Composite Sketch generation contract interfaces',
                      'Deposition audio ingestion & speech-to-text pipeline',
                      'Witness reliability scoring and cross-verification',
                      'Automated suspect feature extraction parameters'
                    ]}
                  />
                }
              />
              {/* Sprint 4: Historical CCTV Analytics */}
              <Route path="/cctv-history" element={<HistoricalCCTV />} />
              <Route path="/cctv-history/videos/:id" element={<VideoDetails />} />
              <Route path="/cctv-history/search" element={<FaceSearchPage />} />
              <Route path="/cctv-history/statistics" element={<CCTVStatistics />} />

              <Route
                path="/live-camera"
                element={
                  <ModulePlaceholder
                    title="Live Surveillance Camera Monitor"
                    badge="Live Camera"
                    description="Stream and monitor live RTSP / WebRTC camera feeds across municipal security networks."
                    features={[
                      'RTSP & HLS low-latency video stream player grid',
                      'Bounding-box overlay renderer contracts',
                      'Real-time alert notification triggers',
                      'Camera node health & uptime monitoring'
                    ]}
                  />
                }
              />
              <Route
                path="/reports"
                element={
                  <ModulePlaceholder
                    title="Investigation & Forensic Reports"
                    badge="Reports"
                    description="Generate, review, and export official forensic match reports for law enforcement agencies."
                    features={[
                      'Automated PDF report generation templates',
                      'Supervisor digital signature sign-off workflow',
                      'Audit-compliant chain of custody logs',
                      'Custom report export (PDF, CSV, JSON)'
                    ]}
                  />
                }
              />
              <Route
                path="/analytics"
                element={
                  <ModulePlaceholder
                    title="Predictive Crime & Pattern Analytics"
                    badge="Analytics"
                    description="Analyze crime hotspots, temporal match trends, and predictive suspect movement heatmaps."
                    features={[
                      'Geospatial crime hotspot heatmaps',
                      'Temporal match trend distribution charts',
                      'Cross-case correlation engine',
                      'Departmental KPI & workload metrics'
                    ]}
                  />
                }
              />
            </Route>
          </Route>

          {/* Root Redirect & 404 */}
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
};
