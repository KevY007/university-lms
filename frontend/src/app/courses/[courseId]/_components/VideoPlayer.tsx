"use client";

import { useRef, useState } from "react";
import { getMediaStreamUrl } from "@/lib/api";

interface VideoPlayerProps {
  uploadId: number;
  name: string;
}

export default function VideoPlayer({ uploadId, name }: VideoPlayerProps) {
  const [error, setError] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);
  const src = getMediaStreamUrl(uploadId);

  return (
    <div className="rounded-xl overflow-hidden bg-black shadow-lg">
      {error ? (
        <div className="flex items-center justify-center h-40 text-sm text-red-400 p-4 text-center">
          Failed to load video. Check your connection or try downloading.
        </div>
      ) : (
        <video
          ref={videoRef}
          src={src}
          controls
          preload="metadata"
          className="w-full max-h-72 object-contain"
          onError={() => setError(true)}
          title={name}
        />
      )}
    </div>
  );
}
