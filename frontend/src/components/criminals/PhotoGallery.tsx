import React, { useState } from 'react';
import { Camera, Trash2, Maximize2, X, Download, Tag } from 'lucide-react';
import { CriminalImage } from '../../types';

interface PhotoGalleryProps {
  images: CriminalImage[];
  onDeleteImage?: (imageId: number) => void;
  canEdit?: boolean;
}

export const PhotoGallery: React.FC<PhotoGalleryProps> = ({
  images,
  onDeleteImage,
  canEdit = true
}) => {
  const [selectedImage, setSelectedImage] = useState<CriminalImage | null>(null);

  const getImageTypeBadge = (type: string) => {
    switch (type) {
      case 'front':
        return 'bg-cyan-500/20 text-cyan-300 border-cyan-500/30';
      case 'left_profile':
        return 'bg-indigo-500/20 text-indigo-300 border-indigo-500/30';
      case 'right_profile':
        return 'bg-purple-500/20 text-purple-300 border-purple-500/30';
      default:
        return 'bg-slate-800 text-slate-300 border-slate-700';
    }
  };

  return (
    <div className="space-y-4">
      {images.length === 0 ? (
        <div className="glass-panel p-8 rounded-3xl text-center space-y-3 border border-slate-800">
          <div className="w-12 h-12 mx-auto rounded-2xl bg-slate-900 border border-slate-800 flex items-center justify-center text-slate-500">
            <Camera className="w-6 h-6" />
          </div>
          <p className="text-sm font-semibold text-slate-300">No Photographs Ingested</p>
          <p className="text-xs text-slate-500">Upload mugshots or profile photos for biometric forensic profiling.</p>
        </div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
          {images.map((img) => (
            <div
              key={img.id}
              className="glass-panel rounded-2xl overflow-hidden group relative border border-slate-800 bg-slate-900/60 aspect-square"
            >
              <img
                src={img.image_path}
                alt={`Mugshot ${img.image_type}`}
                className="w-full h-full object-cover group-hover:scale-105 transition duration-300"
              />

              {/* Badge overlay */}
              <div className="absolute top-2 left-2 z-10">
                <span className={`px-2 py-0.5 rounded-md text-[10px] font-bold uppercase tracking-wider border ${getImageTypeBadge(img.image_type)}`}>
                  {img.image_type.replace('_', ' ')}
                </span>
              </div>

              {/* Hover controls overlay */}
              <div className="absolute inset-0 bg-slate-950/70 opacity-0 group-hover:opacity-100 transition duration-200 flex items-center justify-center space-x-2 z-20">
                <button
                  type="button"
                  onClick={() => setSelectedImage(img)}
                  className="p-2 rounded-xl bg-slate-800 text-cyan-400 hover:bg-cyan-500 hover:text-slate-950 transition"
                  title="Expand Inspection"
                >
                  <Maximize2 className="w-4 h-4" />
                </button>

                {canEdit && onDeleteImage && (
                  <button
                    type="button"
                    onClick={() => onDeleteImage(img.id)}
                    className="p-2 rounded-xl bg-slate-800 text-rose-400 hover:bg-rose-600 hover:text-white transition"
                    title="Delete Image"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Lightbox Modal */}
      {selectedImage && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/90 backdrop-blur-md animate-fadeIn">
          <div className="relative max-w-3xl w-full glass-panel p-4 rounded-3xl border border-slate-800 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center space-x-2">
                <Tag className="w-4 h-4 text-cyan-400" />
                <span className="text-xs font-bold uppercase text-slate-200">
                  {selectedImage.image_type.replace('_', ' ')} MUGSHOT
                </span>
              </div>
              <button
                onClick={() => setSelectedImage(null)}
                className="p-1.5 rounded-xl text-slate-400 hover:text-white hover:bg-slate-800 transition"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="max-h-[70vh] flex items-center justify-center overflow-hidden rounded-2xl bg-slate-900">
              <img
                src={selectedImage.image_path}
                alt="Enlarged forensic view"
                className="max-h-[70vh] object-contain rounded-2xl"
              />
            </div>

            <div className="flex items-center justify-between text-xs text-slate-400 pt-2">
              <span>Uploaded: {new Date(selectedImage.uploaded_at).toLocaleString()}</span>
              <a
                href={selectedImage.image_path}
                download
                target="_blank"
                rel="noreferrer"
                className="flex items-center space-x-1 text-cyan-400 hover:text-cyan-300 font-semibold"
              >
                <Download className="w-4 h-4" />
                <span>Download Asset</span>
              </a>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
