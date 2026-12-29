import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Crosshair, ImagePlus, MapPin, Trash2, UploadCloud } from 'lucide-react';

import { categoriesApi, issuesApi, uploadsApi } from '@/api/services';
import { LazyLocationPickerMap } from '@/components/map/LazyMaps';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import type { IssueCategory, IssueSeverity } from '@/types/api';

const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const ALLOWED_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp']);

export function ReportIssuePage({
  listPath = '/citizen/complaints',
  dashboardPath = '/citizen/dashboard',
  heading = 'Report a Civic Issue',
  subtitle = 'Pin the exact issue location on the map so PostGIS can match it to a verified authority.',
}: {
  listPath?: string;
  dashboardPath?: string;
  heading?: string;
  subtitle?: string;
} = {}) {
  const navigate = useNavigate();
  const { showToast } = useToast();
  const { refreshUnreadCount } = useAuth();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const idempotencyRef = useRef<{ fingerprint: string; key: string } | null>(null);

  const [categories, setCategories] = useState<IssueCategory[]>([]);
  const [catLoading, setCatLoading] = useState(true);

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [categoryId, setCategoryId] = useState<number | ''>('');
  const [severity, setSeverity] = useState<IssueSeverity>('medium');
  const [address, setAddress] = useState('');
  const [latitude, setLatitude] = useState<number | null>(null);
  const [longitude, setLongitude] = useState<number | null>(null);
  const [locating, setLocating] = useState(false);

  const [imageFile, setImageFile] = useState<File | null>(null);
  const [imagePreview, setImagePreview] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const data = await categoriesApi.list();
        setCategories(data);
        if (data.length > 0) {
          setCategoryId(data[0].id);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unable to load issue categories.');
      } finally {
        setCatLoading(false);
      }
    })();
  }, []);

  useEffect(() => {
    return () => {
      if (imagePreview) URL.revokeObjectURL(imagePreview);
    };
  }, [imagePreview]);

  function handleUseMyLocation() {
    if (!navigator.geolocation) {
      showToast('Browser geolocation is unavailable. Click the map to select a location.', 'error');
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLatitude(Number(pos.coords.latitude.toFixed(6)));
        setLongitude(Number(pos.coords.longitude.toFixed(6)));
        setLocating(false);
        showToast('Location captured from your device.', 'success');
      },
      (geoErr) => {
        setLocating(false);
        showToast(
          geoErr.message || 'Location permission denied. Click directly on the map instead.',
          'error',
        );
      },
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  }

  function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!ALLOWED_TYPES.has(file.type)) {
      showToast('Please select a JPEG, PNG, or WebP image.', 'error');
      e.target.value = '';
      return;
    }
    if (file.size > MAX_IMAGE_BYTES) {
      showToast('Image must be 10 MB or smaller.', 'error');
      e.target.value = '';
      return;
    }

    if (imagePreview) URL.revokeObjectURL(imagePreview);
    setImageFile(file);
    setImagePreview(URL.createObjectURL(file));
    setUploadProgress(null);
  }

  function clearImage() {
    if (imagePreview) URL.revokeObjectURL(imagePreview);
    setImageFile(null);
    setImagePreview(null);
    setUploadProgress(null);
    if (fileInputRef.current) fileInputRef.current.value = '';
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (title.trim().length < 3) {
      setError('Issue title must be at least 3 characters.');
      return;
    }
    if (description.trim().length < 5) {
      setError('Please provide a clearer description (at least 5 characters).');
      return;
    }
    if (categoryId === '') {
      setError('Please select an issue category.');
      return;
    }
    if (
      latitude === null ||
      longitude === null ||
      latitude < -90 ||
      latitude > 90 ||
      longitude < -180 ||
      longitude > 180
    ) {
      setError('Please select a valid geographic location on the map.');
      return;
    }

    setSubmitting(true);
    try {
      let imageUrl: string | undefined;
      if (imageFile) {
        setUploadProgress(0);
        const uploaded = await uploadsApi.uploadImage(imageFile, (pct) => {
          setUploadProgress(pct);
        });
        imageUrl = uploaded.url;
      }

      const payload = {
        category_id: Number(categoryId),
        title: title.trim(),
        description: description.trim(),
        latitude,
        longitude,
        address: address.trim() || undefined,
        image_url: imageUrl,
        severity,
      };
      const fingerprint = JSON.stringify(payload);
      if (!idempotencyRef.current || idempotencyRef.current.fingerprint !== fingerprint) {
        const key =
          typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
            ? crypto.randomUUID()
            : `idem-${Date.now()}-${Math.random().toString(36).slice(2)}`;
        idempotencyRef.current = { fingerprint, key };
      }

      const created = await issuesApi.create(payload, idempotencyRef.current.key);
      idempotencyRef.current = null;

      await refreshUnreadCount();
      showToast('Civic issue submitted successfully!', 'success');
      navigate(`${listPath}/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to submit issue.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-navy-900">{heading}</h1>
        <p className="mt-1 text-sm text-slate-600">{subtitle}</p>
      </div>

      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8"
        noValidate
      >
        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            {error}
          </div>
        )}

        <div className="grid gap-5 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label htmlFor="issue-title" className="block text-sm font-medium text-navy-900">
              Issue title
            </label>
            <input
              id="issue-title"
              type="text"
              maxLength={150}
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Large pothole near central bus stop"
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
            />
          </div>

          <div>
            <label htmlFor="issue-category" className="block text-sm font-medium text-navy-900">
              Issue category
            </label>
            <select
              id="issue-category"
              disabled={catLoading}
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value ? Number(e.target.value) : '')}
              className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
            >
              {catLoading ? (
                <option value="">Loading categories…</option>
              ) : (
                categories.map((cat) => (
                  <option key={cat.id} value={cat.id}>
                    {cat.name}
                  </option>
                ))
              )}
            </select>
          </div>

          <div>
            <label htmlFor="issue-severity" className="block text-sm font-medium text-navy-900">
              Estimated severity
            </label>
            <select
              id="issue-severity"
              value={severity}
              onChange={(e) => setSeverity(e.target.value as IssueSeverity)}
              className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
            >
              <option value="low">Low — minor inconvenience</option>
              <option value="medium">Medium — needs attention</option>
              <option value="high">High — safety or service risk</option>
              <option value="critical">Critical — immediate hazard</option>
            </select>
          </div>

          <div className="sm:col-span-2">
            <label htmlFor="issue-description" className="block text-sm font-medium text-navy-900">
              Description
            </label>
            <textarea
              id="issue-description"
              rows={4}
              maxLength={4000}
              required
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe the problem, exact landmark, and any safety hazards."
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
            />
          </div>
        </div>

        {/* Location Selection */}
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-sm font-medium text-navy-900">Geographic location</p>
              <p className="text-xs text-slate-500">
                Click anywhere on the map to drop a pin, or allow browser geolocation.
              </p>
            </div>
            <button
              type="button"
              disabled={locating}
              onClick={handleUseMyLocation}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-navy-900 transition hover:bg-slate-50 disabled:opacity-50"
            >
              <Crosshair className="h-3.5 w-3.5 text-civic-600" />
              {locating ? 'Locating…' : 'Use my location'}
            </button>
          </div>

          <LazyLocationPickerMap
            latitude={latitude}
            longitude={longitude}
            onSelect={(lat, lng) => {
              setLatitude(lat);
              setLongitude(lng);
            }}
            heightClass="h-80"
          />

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label htmlFor="issue-lat" className="block text-xs font-medium text-slate-600">
                Latitude
              </label>
              <input
                id="issue-lat"
                type="number"
                step="0.000001"
                min={-90}
                max={90}
                value={latitude ?? ''}
                onChange={(e) =>
                  setLatitude(e.target.value === '' ? null : Number(e.target.value))
                }
                placeholder="e.g. 12.9716"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs outline-none focus:border-brand-500"
              />
            </div>
            <div>
              <label htmlFor="issue-lng" className="block text-xs font-medium text-slate-600">
                Longitude
              </label>
              <input
                id="issue-lng"
                type="number"
                step="0.000001"
                min={-180}
                max={180}
                value={longitude ?? ''}
                onChange={(e) =>
                  setLongitude(e.target.value === '' ? null : Number(e.target.value))
                }
                placeholder="e.g. 77.5946"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs outline-none focus:border-brand-500"
              />
            </div>
            <div>
              <label htmlFor="issue-address" className="block text-xs font-medium text-slate-600">
                Address / landmark <span className="text-slate-400">(optional)</span>
              </label>
              <input
                id="issue-address"
                type="text"
                maxLength={500}
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder="Near Main Market"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs outline-none focus:border-brand-500"
              />
            </div>
          </div>
          {latitude !== null && longitude !== null && (
            <p className="inline-flex items-center gap-1.5 text-xs text-civic-700">
              <MapPin className="h-3.5 w-3.5" />
              Selected pin: {latitude.toFixed(6)}, {longitude.toFixed(6)}
            </p>
          )}
        </div>

        {/* Image Upload */}
        <div className="space-y-2.5">
          <label className="block text-sm font-medium text-navy-900">
            Photo evidence <span className="font-normal text-slate-400">(optional · JPEG/PNG/WebP, max 10 MB)</span>
          </label>
          <input
            ref={fileInputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={handleFileChange}
            className="hidden"
          />

          {imagePreview ? (
            <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50 p-3">
              <img
                src={imagePreview}
                alt="Selected issue preview"
                className="max-h-72 w-full rounded-lg object-contain"
              />
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <span className="truncate text-xs text-slate-600">
                  {imageFile?.name} ({Math.round((imageFile?.size || 0) / 1024)} KB)
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Replace
                  </button>
                  <button
                    type="button"
                    onClick={clearImage}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Remove
                  </button>
                </div>
              </div>
              {uploadProgress !== null && (
                <div className="mt-3">
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                    <div
                      className="h-full rounded-full bg-civic-600 transition-all"
                      style={{ width: `${uploadProgress}%` }}
                    />
                  </div>
                  <p className="mt-1 text-xs text-slate-500">Uploading image: {uploadProgress}%</p>
                </div>
              )}
            </div>
          ) : (
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="flex w-full flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50/60 px-6 py-8 text-center transition hover:border-brand-500 hover:bg-brand-50/30"
            >
              <ImagePlus className="h-7 w-7 text-slate-400" />
              <span className="mt-2 text-sm font-medium text-navy-900">
                Click to select a photo
              </span>
              <span className="mt-0.5 text-xs text-slate-500">
                Validated server-side for format &amp; safety before storage
              </span>
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-end gap-3 border-t border-slate-200 pt-5">
          <button
            type="button"
            onClick={() => navigate(dashboardPath)}
            className="rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700 disabled:opacity-50"
          >
            <UploadCloud className="h-4 w-4" />
            {submitting ? 'Submitting…' : 'Submit Complaint'}
          </button>
        </div>
      </form>
    </div>
  );
}
