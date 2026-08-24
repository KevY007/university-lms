"use client";

import { useState } from "react";
import { getMediaStreamUrl } from "@/lib/api";

interface AudioPlayerProps {
  uploadId: number;
  name: string;
}

export default function AudioPlayer({ uploadId, name }: AudioPlayerProps) {
  const [error, setError] = useState(false);
  const src = getMediaStreamUrl(uploadId);

  return (
    <div className="rounded-xl border dark:border-slate-700 bg-white dark:bg-slate-800 p-4 shadow-sm">
      <div className="flex items-center gap-3 mb-3">
        <span className="text-2xl">🎵</span>
        <span className="text-sm font-medium truncate flex-1 dark:text-slate-200">{name}</span>
      </div>
      {error ? (
        <p className="text-sm text-red-500">Failed to load audio.</p>
      ) : (
        <audio
          src={src}
          controls
          preload="metadata"
          className="w-full"
          onError={() => setError(true)}
        />
      )}
    </div>
  );
}
