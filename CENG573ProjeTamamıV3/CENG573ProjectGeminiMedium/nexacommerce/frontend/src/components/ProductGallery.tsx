import React, { useState } from 'react';
import { ProductImage } from '../types';

export const ProductGallery: React.FC<{ images: ProductImage[]; productName: string }> = ({
  images,
  productName,
}) => {
  const [activeIdx, setActiveIdx] = useState(0);
  const active = images[activeIdx] || images[0];

  if (!active) {
    return (
      <div className="aspect-4/3 rounded-2xl bg-slate-100 flex items-center justify-center text-slate-400">
        No Product Image
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="aspect-4/3 overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <img
          src={active.url}
          alt={active.alt_text || productName}
          fetchPriority="high"
          className="h-full w-full object-cover"
        />
      </div>
      {images.length > 1 && (
        <div className="flex gap-2.5 overflow-x-auto pb-1">
          {images.map((img, i) => (
            <button
              key={img.id}
              type="button"
              onClick={() => setActiveIdx(i)}
              className={`h-16 w-20 shrink-0 overflow-hidden rounded-xl border-2 ${
                i === activeIdx ? 'border-indigo-600' : 'border-slate-200 opacity-75 hover:opacity-100'
              }`}
            >
              <img src={img.url} alt={img.alt_text || productName} className="h-full w-full object-cover" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
};
