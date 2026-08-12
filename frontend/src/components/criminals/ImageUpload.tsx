import React, { useState, useRef } from 'react';
import { UploadCloud, Image as ImageIcon, X, CheckCircle2, AlertCircle } from 'lucide-react';
import { ImageType } from '../../types';

interface ImageUploadProps {
  onUpload: (file: File, type: ImageType) => Promise<void>;
  isLoading?: boolean;
}

export const ImageUpload: React.FC<ImageUploadProps> = ({ onUpload, isLoading = false }) => {
  const [dragActive, setDragActive] = useState(false);
  const [selectedType, setSelectedType] = useState<ImageType>('front');
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true);
    } else if (e.type === 'dragleave') {
      setDragActive(false);
    }
  };

  const processFile = (file: File) => {
    setError(null);
    setSuccess(false);

    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setError('Invalid file type. Upload JPEG, PNG, or WEBP images.');
      return;
    }

    if (file.size > 10 * 1024 * 1024) {
      setError('File size exceeds 10 MB limit.');
      return;
    }

    setSelectedFile(file);
    const reader = new FileReader();
    reader.onloadend = () => {
      setPreviewUrl(reader.result as string);
    };
    reader.readAsDataURL(file);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);

    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      processFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      processFile(e.target.files[0]);
    }
  };

  const handleUploadSubmit = async () => {
    if (!selectedFile) return;
    try {
      await onUpload(selectedFile, selectedType);
      setSuccess(true);
      setSelectedFile(null);
      setPreviewUrl(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
    } catch (err: any) {
      setError(err.response?.data?.message || 'Failed to upload photo.');
    }
  };

  return (
    <div className="glass-panel p-6 rounded-3xl space-y-4 border border-slate-800">
      <div className="flex items-center justify-between">
        <h4 className="font-bold text-sm text-slate-200">Mugshot & Profile Image Upload</h4>
        <div className="flex items-center space-x-2">
          <label className="text-xs text-slate-400 font-semibold">Image Classification:</label>
          <select
            value={selectedType}
            onChange={(e) => setSelectedType(e.target.value as ImageType)}
            className="bg-slate-900 border border-slate-800 rounded-xl px-3 py-1.5 text-xs text-cyan-400 font-semibold focus:outline-none focus:border-cyan-500"
          >
            <option value="front">Front Mugshot</option>
            <option value="left_profile">Left Profile</option>
            <option value="right_profile">Right Profile</option>
            <option value="additional">Additional / Marks</option>
          </select>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs flex items-center space-x-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {success && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs flex items-center space-x-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>Image asset successfully uploaded and indexed.</span>
        </div>
      )}

      {/* Drag & Drop Zone */}
      <div
        onDragEnter={handleDrag}
        onDragLeave={handleDrag}
        onDragOver={handleDrag}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
        className={`border-2 border-dashed rounded-2xl p-8 text-center cursor-pointer transition flex flex-col items-center justify-center space-y-3 ${
          dragActive
            ? 'border-cyan-400 bg-cyan-500/10'
            : 'border-slate-800 bg-slate-900/40 hover:border-slate-700 hover:bg-slate-900/80'
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          onChange={handleFileChange}
          className="hidden"
        />

        <div className="w-12 h-12 rounded-2xl bg-slate-900 border border-slate-800 flex items-center justify-center text-cyan-400">
          <UploadCloud className="w-6 h-6" />
        </div>

        <div>
          <p className="text-xs font-bold text-slate-200">
            Drag & Drop mugshot photo here, or <span className="text-cyan-400 underline">Browse</span>
          </p>
          <p className="text-[11px] text-slate-500 mt-1">Supports JPG, PNG, WEBP (Max 10 MB)</p>
        </div>
      </div>

      {/* Preview Section */}
      {previewUrl && (
        <div className="p-4 bg-slate-900/80 rounded-2xl border border-slate-800 flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <img src={previewUrl} alt="Preview" className="w-14 h-14 object-cover rounded-xl border border-slate-700" />
            <div>
              <p className="text-xs font-bold text-slate-200 truncate max-w-[200px]">{selectedFile?.name}</p>
              <p className="text-[10px] text-cyan-400 uppercase font-semibold mt-0.5">
                Type: {selectedType.replace('_', ' ')}
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-2">
            <button
              type="button"
              onClick={() => {
                setPreviewUrl(null);
                setSelectedFile(null);
              }}
              className="p-2 rounded-xl text-slate-400 hover:text-white hover:bg-slate-800"
            >
              <X className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={handleUploadSubmit}
              disabled={isLoading}
              className="px-4 py-2 rounded-xl bg-cyan-500 text-slate-950 font-bold text-xs hover:bg-cyan-400 transition disabled:opacity-50"
            >
              {isLoading ? 'Uploading...' : 'Confirm Upload'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
