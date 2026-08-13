import React, { useState } from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  Edit3,
  Trash2,
  Shield,
  User,
  Activity,
  FileText,
  Camera,
  MapPin,
  Clock,
  AlertTriangle,
  FolderArchive,
  BookOpen
} from 'lucide-react';

import { criminalService } from '../../services/criminalService';
import { PhotoGallery } from '../../components/criminals/PhotoGallery';
import { ConfirmationDialog } from '../../components/common/ConfirmationDialog';

export const CriminalDetails: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [activeTab, setActiveTab] = useState<'overview' | 'history' | 'photos' | 'files' | 'notes' | 'activity'>('overview');
  const [showDeleteModal, setShowDeleteModal] = useState(false);

  const { data: criminal, isLoading, isError } = useQuery({
    queryKey: ['criminal', id],
    queryFn: () => criminalService.getCriminalById(Number(id)),
    enabled: Boolean(id),
  });

  const deleteMutation = useMutation({
    mutationFn: (criminalId: number) => criminalService.deleteCriminal(criminalId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['criminals'] });
      queryClient.invalidateQueries({ queryKey: ['criminalStats'] });
      navigate('/criminals');
    },
  });

  if (isLoading) {
    return (
      <div className="p-12 text-center">
        <div className="w-8 h-8 border-2 border-cyan-500/30 border-t-cyan-500 rounded-full animate-spin mx-auto mb-3"></div>
        <p className="text-xs text-slate-400">Loading criminal dossier from database...</p>
      </div>
    );
  }

  if (isError || !criminal) {
    return (
      <div className="glass-panel p-8 rounded-3xl text-center space-y-4 max-w-md mx-auto my-12 border border-slate-800">
        <AlertTriangle className="w-10 h-10 text-rose-400 mx-auto" />
        <h2 className="text-lg font-bold text-slate-100">Dossier Not Found</h2>
        <p className="text-xs text-slate-400">The requested criminal record does not exist or has been deleted.</p>
        <Link to="/criminals" className="inline-block px-4 py-2 bg-cyan-500 text-slate-950 font-bold text-xs rounded-xl">
          Return to Registry
        </Link>
      </div>
    );
  }

  const frontImage = criminal.images.find((img) => img.image_type === 'front') || criminal.images[0];

  return (
    <div className="max-w-6xl mx-auto space-y-6 pb-12">
      {/* Navigation Header */}
      <div className="flex items-center justify-between">
        <Link
          to="/criminals"
          className="inline-flex items-center space-x-2 text-xs font-semibold text-slate-400 hover:text-white transition"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Criminal Registry</span>
        </Link>

        <div className="flex items-center space-x-2">
          <Link
            to={`/criminals/edit/${criminal.id}`}
            className="flex items-center space-x-1.5 px-4 py-2 rounded-xl bg-slate-900 border border-slate-800 text-xs font-semibold text-slate-300 hover:text-white transition"
          >
            <Edit3 className="w-3.5 h-3.5" />
            <span>Edit Profile</span>
          </Link>

          <button
            onClick={() => setShowDeleteModal(true)}
            className="flex items-center space-x-1.5 px-4 py-2 rounded-xl bg-rose-500/10 border border-rose-500/20 text-xs font-semibold text-rose-400 hover:bg-rose-500/20 transition"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Delete</span>
          </button>
        </div>
      </div>

      {/* Main Dossier Banner */}
      <div className="glass-panel p-6 md:p-8 rounded-3xl relative overflow-hidden border border-slate-800 space-y-6">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="flex items-center space-x-5">
            {/* Primary Image Avatar */}
            <div className="w-24 h-24 md:w-28 md:h-28 rounded-2xl bg-slate-900 overflow-hidden border-2 border-slate-700 shrink-0 shadow-xl">
              {frontImage ? (
                <img src={frontImage.image_path} alt={criminal.full_name} className="w-full h-full object-cover" />
              ) : (
                <div className="w-full h-full flex flex-col items-center justify-center text-slate-600 bg-slate-950">
                  <Shield className="w-8 h-8 mb-1 text-slate-700" />
                  <span className="text-[9px] uppercase font-bold">No Photo</span>
                </div>
              )}
            </div>

            <div>
              <div className="flex items-center space-x-2 mb-1">
                <span className="text-xs font-mono font-bold text-cyan-400 bg-cyan-500/10 border border-cyan-500/20 px-2 py-0.5 rounded-md">
                  {criminal.criminal_code}
                </span>
                <span
                  className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase border ${
                    criminal.danger_level === 'Extreme'
                      ? 'bg-rose-500/10 text-rose-400 border-rose-500/30'
                      : 'bg-amber-500/10 text-amber-400 border-amber-500/30'
                  }`}
                >
                  {criminal.danger_level} Risk
                </span>
              </div>

              <h1 className="text-2xl md:text-3xl font-extrabold text-white tracking-tight">
                {criminal.full_name}
              </h1>

              {criminal.alias && (
                <p className="text-sm font-semibold text-indigo-400 italic mt-0.5">
                  Known Alias: "{criminal.alias}"
                </p>
              )}

              <p className="text-xs text-slate-400 mt-2">
                Offense Category: <strong className="text-slate-200">{criminal.category_name}</strong>
              </p>
            </div>
          </div>

          <div className="flex flex-col items-end justify-center space-y-2">
            <span
              className={`px-4 py-1.5 rounded-xl text-xs font-extrabold uppercase tracking-wider shadow-lg ${
                criminal.arrest_status === 'WANTED'
                  ? 'bg-rose-600 text-white'
                  : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
              }`}
            >
              STATUS: {criminal.arrest_status}
            </span>
            <span className="text-[11px] text-slate-500 font-mono">
              Indexed: {new Date(criminal.created_at).toLocaleDateString()}
            </span>
          </div>
        </div>

        {/* Details Navigation Tabs (6 Tabs mandated) */}
        <div className="flex items-center space-x-2 border-t border-slate-800 pt-4 overflow-x-auto">
          {[
            { key: 'overview', label: 'Overview', icon: User },
            { key: 'history', label: 'Crime History', icon: Shield },
            { key: 'photos', label: `Photographs (${criminal.images.length})`, icon: Camera },
            { key: 'files', label: 'Case Files', icon: FolderArchive },
            { key: 'notes', label: 'Notes', icon: FileText },
            { key: 'activity', label: 'Activity Logs', icon: Clock },
          ].map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                onClick={() => setActiveTab(tab.key as any)}
                className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center space-x-2 whitespace-nowrap ${
                  isActive
                    ? 'bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20'
                    : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Tab Contents */}
      {/* 1. Overview */}
      {activeTab === 'overview' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="glass-panel p-6 rounded-3xl space-y-4 border border-slate-800">
            <h3 className="text-sm font-bold text-slate-200 uppercase tracking-wider pb-2 border-b border-slate-800">
              Personal Identity Parameters
            </h3>
            <div className="space-y-2.5 text-xs">
              <div className="flex justify-between py-1 border-b border-slate-800/60">
                <span className="text-slate-400">Full Name:</span>
                <span className="font-bold text-slate-200">{criminal.full_name}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-800/60">
                <span className="text-slate-400">Alias:</span>
                <span className="font-semibold text-indigo-400">{criminal.alias || 'None'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-800/60">
                <span className="text-slate-400">Gender:</span>
                <span className="text-slate-200">{criminal.gender}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-800/60">
                <span className="text-slate-400">Date of Birth:</span>
                <span className="text-slate-200">{criminal.dob || 'Unknown'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-800/60">
                <span className="text-slate-400">Age:</span>
                <span className="text-slate-200">{criminal.age ? `${criminal.age} years` : 'Unknown'}</span>
              </div>
              <div className="flex justify-between py-1">
                <span className="text-slate-400">Nationality:</span>
                <span className="text-slate-200 font-semibold">{criminal.nationality}</span>
              </div>
            </div>
          </div>

          <div className="glass-panel p-6 rounded-3xl space-y-4 border border-slate-800">
            <h3 className="text-sm font-bold text-slate-200 uppercase tracking-wider pb-2 border-b border-slate-800">
              Physical Characteristics
            </h3>
            <div className="space-y-2.5 text-xs">
              <div className="flex justify-between py-1 border-b border-slate-800/60">
                <span className="text-slate-400">Height:</span>
                <span className="text-slate-200">{criminal.height || 'Unrecorded'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-800/60">
                <span className="text-slate-400">Weight:</span>
                <span className="text-slate-200">{criminal.weight || 'Unrecorded'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-800/60">
                <span className="text-slate-400">Eye Color:</span>
                <span className="text-slate-200">{criminal.eye_color || 'Unrecorded'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-800/60">
                <span className="text-slate-400">Hair Color:</span>
                <span className="text-slate-200">{criminal.hair_color || 'Unrecorded'}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-800/60">
                <span className="text-slate-400">Facial Marks / Scars:</span>
                <span className="text-slate-300 italic">{criminal.facial_marks || 'None'}</span>
              </div>
              <div className="flex justify-between py-1">
                <span className="text-slate-400">Tattoos / Inscriptions:</span>
                <span className="text-slate-300 italic">{criminal.tattoo || 'None'}</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 2. Crime History */}
      {activeTab === 'history' && (
        <div className="glass-panel p-6 md:p-8 rounded-3xl space-y-6 border border-slate-800">
          <h3 className="text-base font-bold text-slate-100 pb-3 border-b border-slate-800">
            Criminal History & Offense Dossier
          </h3>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-4">
              <div className="p-4 bg-slate-900/60 rounded-2xl border border-slate-800">
                <p className="text-[10px] uppercase font-bold text-slate-400">Primary Offense Category</p>
                <p className="text-lg font-extrabold text-cyan-400 mt-1">{criminal.category_name}</p>
              </div>

              <div className="p-4 bg-slate-900/60 rounded-2xl border border-slate-800">
                <p className="text-[10px] uppercase font-bold text-slate-400">Last Seen Information</p>
                <p className="text-sm font-semibold text-slate-200 mt-1">Date: {criminal.last_seen || 'Unknown'}</p>
                <p className="text-xs text-slate-400 mt-1 flex items-center space-x-1">
                  <MapPin className="w-3.5 h-3.5 text-cyan-400" />
                  <span>{criminal.last_seen_location || 'Location unverified'}</span>
                </p>
              </div>
            </div>

            <div className="p-4 bg-slate-900/60 rounded-2xl border border-slate-800 space-y-2">
              <p className="text-[10px] uppercase font-bold text-slate-400">Crime Description & Modus Operandi</p>
              <p className="text-xs text-slate-300 leading-relaxed whitespace-pre-line">
                {criminal.crime_description || 'No detailed offense description recorded.'}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* 3. Photographs */}
      {activeTab === 'photos' && (
        <PhotoGallery images={criminal.images} canEdit={false} />
      )}

      {/* 4. Case Files */}
      {activeTab === 'files' && (
        <div className="glass-panel p-6 md:p-8 rounded-3xl space-y-4 border border-slate-800 text-center">
          <FolderArchive className="w-12 h-12 text-slate-600 mx-auto" />
          <h3 className="text-base font-bold text-slate-200">Attached Evidence & Warrant Documents</h3>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            Warrant PDF forms, forensic ballistics reports, and court deposition transcripts linked to criminal code {criminal.criminal_code}.
          </p>
          <button className="px-4 py-2 bg-slate-900 border border-slate-800 rounded-xl text-xs font-semibold text-cyan-400 hover:bg-slate-800 transition">
            Attach Evidence Document
          </button>
        </div>
      )}

      {/* 5. Notes */}
      {activeTab === 'notes' && (
        <div className="glass-panel p-6 md:p-8 rounded-3xl space-y-4 border border-slate-800">
          <h3 className="text-base font-bold text-slate-100 pb-3 border-b border-slate-800">
            Confidential Tactical Intelligence Notes
          </h3>
          <div className="p-4 bg-slate-900/60 rounded-2xl border border-slate-800 text-xs text-slate-300 leading-relaxed">
            {criminal.notes || 'No confidential notes recorded for this subject.'}
          </div>
        </div>
      )}

      {/* 6. Activity Logs */}
      {activeTab === 'activity' && (
        <div className="glass-panel p-6 rounded-3xl space-y-4 border border-slate-800">
          <h3 className="text-base font-bold text-slate-100 pb-3 border-b border-slate-800">
            Audit Trail History
          </h3>
          <div className="space-y-3 text-xs">
            <div className="p-3 bg-slate-900/60 rounded-xl border border-slate-800 flex items-center justify-between">
              <div>
                <p className="font-semibold text-slate-200">Record Created</p>
                <p className="text-[11px] text-slate-500">Initial registration into database master index</p>
              </div>
              <span className="text-[11px] font-mono text-cyan-400">{new Date(criminal.created_at).toLocaleString()}</span>
            </div>
            <div className="p-3 bg-slate-900/60 rounded-xl border border-slate-800 flex items-center justify-between">
              <div>
                <p className="font-semibold text-slate-200">Record Last Modified</p>
                <p className="text-[11px] text-slate-500">Profile data or image asset modification</p>
              </div>
              <span className="text-[11px] font-mono text-indigo-400">{new Date(criminal.updated_at).toLocaleString()}</span>
            </div>
          </div>
        </div>
      )}

      {/* Confirmation Dialog */}
      <ConfirmationDialog
        isOpen={showDeleteModal}
        title="Delete Criminal Record"
        message={`Are you sure you want to delete criminal dossier for ${criminal.full_name}?`}
        confirmLabel="Delete Record"
        variant="danger"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate(criminal.id)}
        onClose={() => setShowDeleteModal(false)}
      />
    </div>
  );
};
