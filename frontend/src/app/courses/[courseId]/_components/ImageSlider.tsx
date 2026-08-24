"use client";

import { useState, useEffect, useCallback } from "react";
import { getMediaStreamUrl } from "@/lib/api";
import { CourseUpload } from "@/lib/api";

interface ImageSliderProps {
  images: CourseUpload[];
}

export default function ImageSlider({ images }: ImageSliderProps) {
  const [current, setCurrent] = useState(0);
  const [lightbox, setLightbox] = useState(false);
  const [errors, setErrors] = useState<Set<number>>(new Set());

  const prev = useCallback(() => setCurrent((i) => (i - 1 + images.length) % images.length), [images.length]);
  const next = useCallback(() => setCurrent((i) => (i + 1) % images.length), [images.length]);

  useEffect(() => {
    if (!lightbox) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "ArrowLeft") prev();
      else if (e.key === "ArrowRight") next();
      else if (e.key === "Escape") setLightbox(false);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [lightbox, prev, next]);

  if (images.length === 0) return null;

  const img = images[current];
  const src = getMediaStreamUrl(img.id);
  const hasError = errors.has(img.id);

  return (
    <>
      <div className="rounded-xl overflow-hidden border dark:border-slate-700 bg-white dark:bg-slate-800 shadow-sm">
        {/* Main image */}
        <div
          className="relative bg-gray-100 dark:bg-slate-900 cursor-zoom-in flex items-center justify-center"
          style={{ minHeight: "220px", maxHeight: "320px" }}
          onClick={() => !hasError && setLightbox(true)}
        >
          {hasError ? (
            <span className="text-sm text-red-400 p-4">Failed to load image</span>
          ) : (
            <img
              src={src}
              alt={img.name}
              className="max-w-full max-h-80 object-contain"
              onError={() => setErrors((s) => new Set(s).add(img.id))}
            />
          )}

          {/* Expand hint */}
          {!hasError && (
            <span className="absolute top-2 right-2 bg-black/40 text-white text-xs px-2 py-1 rounded-full pointer-events-none">
              Click to expand
            </span>
          )}

          {/* Nav arrows */}
          {images.length > 1 && (
            <>
              <button
                onClick={(e) => { e.stopPropagation(); prev(); }}
                className="absolute left-2 top-1/2 -translate-y-1/2 bg-black/50 hover:bg-black/70 text-white rounded-full w-8 h-8 flex items-center justify-center text-lg transition-colors"
              >
                ‹
              </button>
              <button
                onClick={(e) => { e.stopPropagation(); next(); }}
                className="absolute right-2 top-1/2 -translate-y-1/2 bg-black/50 hover:bg-black/70 text-white rounded-full w-8 h-8 flex items-center justify-center text-lg transition-colors"
              >
                ›
              </button>
            </>
          )}
        </div>

        {/* Caption + dots */}
        <div className="px-4 py-2 text-sm text-gray-600 dark:text-slate-400 flex items-center justify-between">
          <span className="truncate max-w-xs">{img.name}</span>
          {images.length > 1 && (
            <span className="text-xs text-gray-400 dark:text-slate-500 shrink-0 ml-2">
              {current + 1} / {images.length}
            </span>
          )}
        </div>

        {/* Thumbnail strip */}
        {images.length > 1 && (
          <div className="flex gap-1 px-3 pb-3 overflow-x-auto">
            {images.map((img, i) => (
              <button
                key={img.id}
                onClick={() => setCurrent(i)}
                className={`shrink-0 w-12 h-12 rounded overflow-hidden border-2 transition-colors ${
                  i === current
                    ? "border-blue-500"
                    : "border-transparent opacity-60 hover:opacity-100"
                }`}
              >
                <img
                  src={getMediaStreamUrl(img.id)}
                  alt={img.name}
                  className="w-full h-full object-cover"
                  onError={() => setErrors((s) => new Set(s).add(img.id))}
                />
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Lightbox */}
      {lightbox && (
        <div
          className="fixed inset-0 z-50 bg-black/90 flex items-center justify-center"
          onClick={() => setLightbox(false)}
        >
          <button
            className="absolute top-4 right-4 text-white text-3xl leading-none hover:text-gray-300"
            onClick={() => setLightbox(false)}
          >
            ×
          </button>
          {images.length > 1 && (
            <>
              <button
                onClick={(e) => { e.stopPropagation(); prev(); }}
                className="absolute left-4 top-1/2 -translate-y-1/2 bg-white/10 hover:bg-white/20 text-white rounded-full w-10 h-10 flex items-center justify-center text-2xl transition-colors"
              >
                ‹
              </button>
              <button
                onClick={(e) => { e.stopPropagation(); next(); }}
                className="absolute right-4 top-1/2 -translate-y-1/2 bg-white/10 hover:bg-white/20 text-white rounded-full w-10 h-10 flex items-center justify-center text-2xl transition-colors"
              >
                ›
              </button>
            </>
          )}
          <img
            src={getMediaStreamUrl(images[current].id)}
            alt={images[current].name}
            className="max-w-[90vw] max-h-[90vh] object-contain"
            onClick={(e) => e.stopPropagation()}
          />
          <p className="absolute bottom-6 text-white/70 text-sm">
            {images[current].name} — {current + 1} / {images.length}
          </p>
        </div>
      )}
    </>
  );
}
