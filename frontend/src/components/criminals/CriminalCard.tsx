import React from 'react';
import { Link } from 'react-router-dom';
import { Shield, Eye, Edit3, Trash2, MapPin, AlertCircle, Calendar } from 'lucide-react';
import { Criminal } from '../../types';

interface CriminalCardProps {
  criminal: Criminal;
  onDelete?: (id: number) => void;
}

export const CriminalCard: React.FC<CriminalCardProps> = ({ criminal, onDelete }) => {
  const getDangerBadge = (level: string) => {
    switch (level) {
      case 'Extreme':
        return 'bg-rose-500/10 text-rose-400 border-rose-500/30';
      case 'High':
        return 'bg-amber-500/10 text-amber-400 border-amber-500/30';
      case 'Medium':
        return 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30';
      default:
        return 'bg-slate-800 text-slate-400 border-slate-700';
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'WANTED':
        return 'bg-rose-500 text-white font-black tracking-wider';
      case 'ARRESTED':
      case 'IN_CUSTODY':
        return 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30';
      case 'ON_BAIL':
        return 'bg-amber-500/20 text-amber-400 border-amber-500/30';
      default:
        return 'bg-slate-800 text-slate-400';
    }
  };

  // Find front image or primary mugshot
  const frontImage = criminal.images.find(img => img.image_type === 'front') || criminal.images[0];
  const imageUrl = frontImage ? frontImage.image_path : null;

  return (
    <div className="glass-panel-interactive rounded-3xl overflow-hidden flex flex-col justify-between group border border-slate-800">
      {/* Header Image / Placeholder */}
      <div className="relative h-48 bg-slate-900 overflow-hidden">
        {imageUrl ? (
          <img
            src={imageUrl}
            alt={criminal.full_name}
            className="w-full h-full object-cover object-top group-hover:scale-105 transition duration-300"
          />
        ) : (
          <div className="w-full h-full flex flex-col items-center justify-center text-slate-600 bg-gradient-to-b from-slate-900 to-slate-950">
            <Shield className="w-12 h-12 mb-2 text-slate-700" />
            <span className="text-[11px] font-semibold tracking-widest uppercase">No Photo Index</span>
          </div>
        )}

        {/* Status Tag Overlay */}
        <div className="absolute top-3 left-3 flex items-center space-x-2">
          <span className={`px-2.5 py-0.5 rounded-md text-[10px] uppercase font-bold border ${getStatusBadge(criminal.arrest_status)}`}>
            {criminal.arrest_status}
          </span>
        </div>

        {/* Danger Level Tag */}
        <div className="absolute top-3 right-3">
          <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase border ${getDangerBadge(criminal.danger_level)}`}>
            {criminal.danger_level} Risk
          </span>
        </div>
      </div>

      {/* Content Info */}
      <div className="p-5 space-y-3 flex-1">
        <div>
          <span className="text-[10px] font-mono text-cyan-400 uppercase tracking-widest font-semibold">
            {criminal.criminal_code}
          </span>
          <h3 className="text-base font-extrabold text-slate-100 group-hover:text-cyan-300 transition truncate">
            {criminal.full_name}
          </h3>
          {criminal.alias && (
            <p className="text-xs text-indigo-400 font-medium italic truncate">
              "{criminal.alias}"
            </p>
          )}
        </div>

        <div className="space-y-1.5 text-xs text-slate-400 border-t border-b border-slate-800/80 py-2.5">
          <div className="flex items-center justify-between">
            <span className="text-slate-500">Category:</span>
            <span className="font-semibold text-slate-300">{criminal.category_name}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-500">Age / Gender:</span>
            <span className="text-slate-300 font-medium">{criminal.age ? `${criminal.age} yrs` : 'N/A'} ({criminal.gender})</span>
          </div>
          {criminal.city && (
            <div className="flex items-center space-x-1 text-slate-400 pt-0.5">
              <MapPin className="w-3.5 h-3.5 text-slate-500 shrink-0" />
              <span className="truncate">{criminal.city}, {criminal.country}</span>
            </div>
          )}
        </div>
      </div>

      {/* Footer Action Toolbar */}
      <div className="px-5 py-3 bg-slate-900/60 border-t border-slate-800 flex items-center justify-between">
        <Link
          to={`/criminals/${criminal.id}`}
          className="flex items-center space-x-1.5 text-xs font-bold text-cyan-400 hover:text-cyan-300 transition"
        >
          <Eye className="w-3.5 h-3.5" />
          <span>Full Dossier</span>
        </Link>

        <div className="flex items-center space-x-1">
          <Link
            to={`/criminals/edit/${criminal.id}`}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
            title="Edit Record"
          >
            <Edit3 className="w-3.5 h-3.5" />
          </Link>
          {onDelete && (
            <button
              onClick={() => onDelete(criminal.id)}
              className="p-1.5 rounded-lg text-rose-400 hover:bg-rose-500/10 transition"
              title="Delete Record"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
