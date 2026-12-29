import { useEffect, useState } from 'react';
import { ImageOff, Loader2 } from 'lucide-react';

import { apiClient, API_ORIGIN } from '@/api/client';

/**
 * Renders uploaded images securely.
 * - Protected backend URLs (`/api/v1/uploads/images/...`) are fetched through the
 *   authenticated Axios client (in-memory Bearer JWT, no tokens in URLs) and
 *   rendered via a temporary object URL.
 * - External http(s) URLs render directly with fallback handling.
 */
export function SafeImage({
  src,
  alt,
  className = 'max-h-96 w-full rounded-xl border border-slate-100 object-contain',
}: {
  src: string;
  alt: string;
  className?: string;
}) {
  const isProtectedBackendImage =
    src.startsWith(`${API_ORIGIN}/api/v1/uploads/images/`) ||
    src.startsWith('/api/v1/uploads/images/');

  const [resolvedSrc, setResolvedSrc] = useState<string | null>(
    isProtectedBackendImage ? null : src,
  );
  const [loading, setLoading] = useState(isProtectedBackendImage);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!isProtectedBackendImage) {
      setResolvedSrc(src);
      setLoading(false);
      setFailed(false);
      return;
    }

    let active = true;
    let objectUrl: string | null = null;
    setLoading(true);
    setFailed(false);

    const requestPath = src.startsWith(API_ORIGIN)
      ? src.slice(API_ORIGIN.length).replace(/^\/api\/v1/, '')
      : src.replace(/^\/api\/v1/, '');

    void apiClient
      .get<Blob>(requestPath, { responseType: 'blob' })
      .then((resp) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(resp.data);
        setResolvedSrc(objectUrl);
      })
      .catch(() => {
        if (!active) return;
        setFailed(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [src, isProtectedBackendImage]);

  if (loading) {
    return (
      <div className="flex h-40 w-full items-center justify-center gap-2 rounded-xl border border-slate-200 bg-slate-50 text-sm text-slate-500">
        <Loader2 className="h-5 w-5 animate-spin text-brand-600" />
        <span>Loading protected image…</span>
      </div>
    );
  }

  if (failed || !resolvedSrc) {
    return (
      <div className="flex h-40 w-full flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-slate-300 bg-slate-50 text-sm text-slate-500">
        <ImageOff className="h-6 w-6 text-slate-400" />
        <span>Image preview is unavailable or access is restricted.</span>
      </div>
    );
  }

  return (
    <img
      src={resolvedSrc}
      alt={alt}
      className={className}
      loading="lazy"
      onError={() => setFailed(true)}
    />
  );
}
