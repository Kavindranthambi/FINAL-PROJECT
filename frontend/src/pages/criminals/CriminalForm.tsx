import React, { useState, useEffect } from 'react';
import { useNavigate, useParams, Link } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  Save,
  Shield,
  User,
  Activity,
  MapPin,
  Camera,
  CheckCircle2,
  AlertCircle
} from 'lucide-react';

import { criminalService } from '../../services/criminalService';
import { Criminal, DangerLevel, ArrestStatus, ImageType } from '../../types';
import { ImageUpload } from '../../components/criminals/ImageUpload';
import { PhotoGallery } from '../../components/criminals/PhotoGallery';

export const CriminalForm: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const isEditMode = Boolean(id);

  const [activeTab, setActiveTab] = useState<'personal' | 'traits' | 'crime' | 'photos'>('personal');
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Form State
  const [formData, setFormData] = useState<Partial<Criminal>>({
    first_name: '',
    last_name: '',
    alias: '',
    gender: 'Male',
    dob: '',
    age: undefined,
    nationality: 'United States',
    phone: '',
    email: '',
    address: '',
    city: '',
    state: '',
    country: 'United States',
    height: '',
    weight: '',
    eye_color: '',
    hair_color: '',
    facial_marks: '',
    tattoo: '',
    danger_level: 'Low',
    crime_category_id: undefined,
    crime_description: '',
    arrest_status: 'WANTED',
    last_seen: '',
    last_seen_location: '',
    notes: '',
  });

  // Fetch Crime Categories
  const { data: categories = [] } = useQuery({
    queryKey: ['categories'],
    queryFn: () => criminalService.getCategories(),
  });

  // Fetch Existing Criminal Data if in Edit Mode
  const { data: existingCriminal, isLoading: loadingCriminal } = useQuery({
    queryKey: ['criminal', id],
    queryFn: () => criminalService.getCriminalById(Number(id)),
    enabled: isEditMode,
  });

  useEffect(() => {
    if (existingCriminal) {
      setFormData(existingCriminal);
    }
  }, [existingCriminal]);

  // Save Mutation
  const saveMutation = useMutation({
    mutationFn: (data: Partial<Criminal>) => {
      if (isEditMode && id) {
        return criminalService.updateCriminal(Number(id), data);
      }
      return criminalService.createCriminal(data);
    },
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ['criminals'] });
      queryClient.invalidateQueries({ queryKey: ['criminalStats'] });
      setSuccessMsg(`Criminal profile ${saved.full_name} (${saved.criminal_code}) saved successfully!`);
      setTimeout(() => {
        navigate(`/criminals/${saved.id}`);
      }, 1500);
    },
    onError: (err: any) => {
      setError(err.response?.data?.message || 'Failed to save criminal record.');
    },
  });

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
    const { name, value } = e.target;
    setFormData((prev) => ({
      ...prev,
      [name]: name === 'age' || name === 'crime_category_id' ? (value ? Number(value) : undefined) : value,
    }));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!formData.first_name || !formData.last_name) {
      setError('First Name and Last Name are required.');
      return;
    }
    saveMutation.mutate(formData);
  };

  // Image Upload Handler
  const handleUploadImage = async (file: File, type: ImageType) => {
    if (!isEditMode || !id) {
      setError('Please save the criminal profile first before uploading mugshot photos.');
      return;
    }
    await criminalService.uploadImage(Number(id), file, type);
    queryClient.invalidateQueries({ queryKey: ['criminal', id] });
  };

  const handleDeleteImage = async (imageId: number) => {
    await criminalService.deleteImage(imageId);
    queryClient.invalidateQueries({ queryKey: ['criminal', id] });
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6 pb-12">
      {/* Header */}
      <div className="flex items-center justify-between">
        <Link
          to="/criminals"
          className="inline-flex items-center space-x-2 text-xs font-semibold text-slate-400 hover:text-white transition"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Criminal Database</span>
        </Link>
        <span className="text-xs font-mono text-cyan-400 font-bold">
          {isEditMode ? `EDIT: ${formData.criminal_code}` : 'NEW CRIMINAL ENTRY'}
        </span>
      </div>

      <div className="glass-panel p-6 rounded-3xl space-y-6 border border-slate-800">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-100">
            {isEditMode ? `Edit Criminal Record: ${formData.first_name} ${formData.last_name}` : 'Register New Suspect / Offender'}
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Complete law enforcement identity profiling, physical characteristics, and legal status.
          </p>
        </div>

        {error && (
          <div className="p-4 rounded-2xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs flex items-center space-x-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {successMsg && (
          <div className="p-4 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs flex items-center space-x-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{successMsg}</span>
          </div>
        )}

        {/* Tab Selector */}
        <div className="flex items-center space-x-2 border-b border-slate-800 pb-3 overflow-x-auto">
          <button
            type="button"
            onClick={() => setActiveTab('personal')}
            className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center space-x-2 ${
              activeTab === 'personal'
                ? 'bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20'
                : 'text-slate-400 hover:bg-slate-900'
            }`}
          >
            <User className="w-4 h-4" />
            <span>1. Identity & Personal</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('traits')}
            className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center space-x-2 ${
              activeTab === 'traits'
                ? 'bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20'
                : 'text-slate-400 hover:bg-slate-900'
            }`}
          >
            <Activity className="w-4 h-4" />
            <span>2. Physical Traits</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('crime')}
            className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center space-x-2 ${
              activeTab === 'crime'
                ? 'bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20'
                : 'text-slate-400 hover:bg-slate-900'
            }`}
          >
            <Shield className="w-4 h-4" />
            <span>3. Crime & Legal Status</span>
          </button>
          {isEditMode && (
            <button
              type="button"
              onClick={() => setActiveTab('photos')}
              className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center space-x-2 ${
                activeTab === 'photos'
                  ? 'bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20'
                  : 'text-slate-400 hover:bg-slate-900'
              }`}
            >
              <Camera className="w-4 h-4" />
              <span>4. Mugshot Photos ({existingCriminal?.images?.length || 0})</span>
            </button>
          )}
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="space-y-6">
          {/* Tab 1: Personal */}
          {activeTab === 'personal' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  First Name <span className="text-rose-400">*</span>
                </label>
                <input
                  type="text"
                  name="first_name"
                  required
                  value={formData.first_name || ''}
                  onChange={handleChange}
                  placeholder="e.g. John"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Last Name <span className="text-rose-400">*</span>
                </label>
                <input
                  type="text"
                  name="last_name"
                  required
                  value={formData.last_name || ''}
                  onChange={handleChange}
                  placeholder="e.g. Doe"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Known Alias / Moniker
                </label>
                <input
                  type="text"
                  name="alias"
                  value={formData.alias || ''}
                  onChange={handleChange}
                  placeholder="e.g. The Viper"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-indigo-300 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Gender
                </label>
                <select
                  name="gender"
                  value={formData.gender || 'Male'}
                  onChange={handleChange}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                >
                  <option value="Male">Male</option>
                  <option value="Female">Female</option>
                  <option value="Other">Other</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Date of Birth
                </label>
                <input
                  type="date"
                  name="dob"
                  value={formData.dob || ''}
                  onChange={handleChange}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Age
                </label>
                <input
                  type="number"
                  name="age"
                  value={formData.age || ''}
                  onChange={handleChange}
                  placeholder="e.g. 35"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Nationality
                </label>
                <input
                  type="text"
                  name="nationality"
                  value={formData.nationality || 'United States'}
                  onChange={handleChange}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Contact Phone
                </label>
                <input
                  type="text"
                  name="phone"
                  value={formData.phone || ''}
                  onChange={handleChange}
                  placeholder="+1 (555) 000-0000"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Email
                </label>
                <input
                  type="email"
                  name="email"
                  value={formData.email || ''}
                  onChange={handleChange}
                  placeholder="suspect@domain.com"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div className="md:col-span-3 grid grid-cols-1 md:grid-cols-3 gap-4 pt-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                    City
                  </label>
                  <input
                    type="text"
                    name="city"
                    value={formData.city || ''}
                    onChange={handleChange}
                    placeholder="New York"
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                    State / Region
                  </label>
                  <input
                    type="text"
                    name="state"
                    value={formData.state || ''}
                    onChange={handleChange}
                    placeholder="NY"
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                    Country
                  </label>
                  <input
                    type="text"
                    name="country"
                    value={formData.country || 'United States'}
                    onChange={handleChange}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>
            </div>
          )}

          {/* Tab 2: Traits */}
          {activeTab === 'traits' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Height
                </label>
                <input
                  type="text"
                  name="height"
                  value={formData.height || ''}
                  onChange={handleChange}
                  placeholder="e.g. 6 ft 1 in (185 cm)"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Weight
                </label>
                <input
                  type="text"
                  name="weight"
                  value={formData.weight || ''}
                  onChange={handleChange}
                  placeholder="e.g. 195 lbs (88 kg)"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Eye Color
                </label>
                <input
                  type="text"
                  name="eye_color"
                  value={formData.eye_color || ''}
                  onChange={handleChange}
                  placeholder="e.g. Brown / Hazel"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Hair Color
                </label>
                <input
                  type="text"
                  name="hair_color"
                  value={formData.hair_color || ''}
                  onChange={handleChange}
                  placeholder="e.g. Black / Shaved"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div className="md:col-span-2">
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Facial Marks / Distinguishing Scars
                </label>
                <textarea
                  name="facial_marks"
                  rows={2}
                  value={formData.facial_marks || ''}
                  onChange={handleChange}
                  placeholder="Describe scars, birthmarks, facial asymmetry, or surgical marks..."
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div className="md:col-span-2">
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Tattoos & Inscriptions
                </label>
                <textarea
                  name="tattoo"
                  rows={2}
                  value={formData.tattoo || ''}
                  onChange={handleChange}
                  placeholder="Detail locations, symbols, text, or gang affiliation tattoos..."
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>
            </div>
          )}

          {/* Tab 3: Crime & Legal Status */}
          {activeTab === 'crime' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Danger / Risk Level
                </label>
                <select
                  name="danger_level"
                  value={formData.danger_level || 'Low'}
                  onChange={handleChange}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs font-bold text-rose-400 focus:outline-none focus:border-cyan-500"
                >
                  <option value="Low">Low Risk</option>
                  <option value="Medium">Medium Risk</option>
                  <option value="High">High Risk</option>
                  <option value="Extreme">Extreme Risk (Armed & Dangerous)</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Crime Category
                </label>
                <select
                  name="crime_category_id"
                  value={formData.crime_category_id || ''}
                  onChange={handleChange}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                >
                  <option value="">Select Category...</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.category_name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Arrest Status
                </label>
                <select
                  name="arrest_status"
                  value={formData.arrest_status || 'WANTED'}
                  onChange={handleChange}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs font-bold text-cyan-400 focus:outline-none focus:border-cyan-500"
                >
                  <option value="WANTED">WANTED</option>
                  <option value="ARRESTED">ARRESTED</option>
                  <option value="IN_CUSTODY">IN CUSTODY</option>
                  <option value="ON_BAIL">ON BAIL</option>
                  <option value="DECEASED">DECEASED</option>
                </select>
              </div>

              <div className="md:col-span-3">
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Crime Summary & Offense Description
                </label>
                <textarea
                  name="crime_description"
                  rows={3}
                  value={formData.crime_description || ''}
                  onChange={handleChange}
                  placeholder="Summarize criminal acts, modus operandi, case numbers, and court charges..."
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Last Seen Date
                </label>
                <input
                  type="text"
                  name="last_seen"
                  value={formData.last_seen || ''}
                  onChange={handleChange}
                  placeholder="e.g. 2026-08-05"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div className="md:col-span-2">
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Last Seen Location
                </label>
                <input
                  type="text"
                  name="last_seen_location"
                  value={formData.last_seen_location || ''}
                  onChange={handleChange}
                  placeholder="e.g. Port Terminal #4, Chicago IL"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div className="md:col-span-3">
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                  Investigator Notes
                </label>
                <textarea
                  name="notes"
                  rows={2}
                  value={formData.notes || ''}
                  onChange={handleChange}
                  placeholder="Confidential tactical notes or intelligence warnings..."
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>
            </div>
          )}

          {/* Tab 4: Photos (Edit Mode) */}
          {activeTab === 'photos' && isEditMode && (
            <div className="space-y-6">
              <ImageUpload onUpload={handleUploadImage} isLoading={false} />
              <PhotoGallery images={existingCriminal?.images || []} onDeleteImage={handleDeleteImage} />
            </div>
          )}

          {/* Submit Action */}
          <div className="flex items-center justify-end space-x-3 pt-4 border-t border-slate-800">
            <Link
              to="/criminals"
              className="px-5 py-2.5 rounded-xl bg-slate-900 border border-slate-800 text-xs font-semibold text-slate-300 hover:text-white transition"
            >
              Cancel
            </Link>

            <button
              type="submit"
              disabled={saveMutation.isPending}
              className="flex items-center space-x-2 px-6 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-600 text-white font-bold text-xs shadow-lg shadow-cyan-500/20 hover:from-cyan-400 hover:to-indigo-500 transition disabled:opacity-50"
            >
              {saveMutation.isPending ? (
                <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin"></div>
              ) : (
                <>
                  <Save className="w-4 h-4" />
                  <span>{isEditMode ? 'Update Criminal Record' : 'Create Criminal Record'}</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
