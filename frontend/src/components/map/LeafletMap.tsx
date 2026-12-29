import { useEffect, useRef } from 'react';
import L from 'leaflet';

// Use a crisp inline SVG marker so Vite production builds never break default marker PNG paths.
const PIN_ICON = L.divIcon({
  className: 'civicsense-map-pin',
  html: `<svg width="28" height="36" viewBox="0 0 28 36" fill="none" xmlns="http://www.w3.org/2000/svg">
    <path d="M14 0C6.27 0 0 6.27 0 14C0 24.5 14 36 14 36C14 36 28 24.5 28 14C28 6.27 21.73 0 14 0Z" fill="#0f1d35"/>
    <circle cx="14" cy="14" r="6" fill="#14b8a6"/>
  </svg>`,
  iconSize: [28, 36],
  iconAnchor: [14, 36],
  popupAnchor: [0, -34],
});

const TILE_URL =
  import.meta.env.VITE_MAP_TILE_URL || 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png';
const TILE_ATTRIBUTION =
  import.meta.env.VITE_MAP_ATTRIBUTION ||
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

const DEFAULT_LAT = Number(import.meta.env.VITE_MAP_DEFAULT_LAT) || 20.5937;
const DEFAULT_LNG = Number(import.meta.env.VITE_MAP_DEFAULT_LNG) || 78.9629;
const DEFAULT_ZOOM = Number(import.meta.env.VITE_MAP_DEFAULT_ZOOM) || 5;

function isValidCoord(lat: number | null | undefined, lng: number | null | undefined): boolean {
  return (
    typeof lat === 'number' &&
    typeof lng === 'number' &&
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    lat >= -90 &&
    lat <= 90 &&
    lng >= -180 &&
    lng <= 180
  );
}

export interface MapMarkerPoint {
  id: string;
  latitude: number;
  longitude: number;
  label: string;
  sublabel?: string;
}

/**
 * Interactive Leaflet + OpenStreetMap coordinate picker for reporting civic issues.
 */
export function LocationPickerMap({
  latitude,
  longitude,
  onSelect,
  heightClass = 'h-72',
}: {
  latitude: number | null;
  longitude: number | null;
  onSelect: (lat: number, lng: number) => void;
  heightClass?: string;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markerRef = useRef<L.Marker | null>(null);
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const hasInitial = isValidCoord(latitude, longitude);
    const map = L.map(containerRef.current).setView(
      hasInitial ? [latitude!, longitude!] : [DEFAULT_LAT, DEFAULT_LNG],
      hasInitial ? 15 : DEFAULT_ZOOM,
    );

    L.tileLayer(TILE_URL, { attribution: TILE_ATTRIBUTION, maxZoom: 19 }).addTo(map);

    map.on('click', (evt: L.LeafletMouseEvent) => {
      const nextLat = Number(evt.latlng.lat.toFixed(6));
      const nextLng = Number(evt.latlng.lng.toFixed(6));
      onSelectRef.current(nextLat, nextLng);
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (isValidCoord(latitude, longitude)) {
      const latlng: L.LatLngExpression = [latitude!, longitude!];
      if (!markerRef.current) {
        markerRef.current = L.marker(latlng, { icon: PIN_ICON }).addTo(map);
      } else {
        markerRef.current.setLatLng(latlng);
      }
      map.setView(latlng, Math.max(map.getZoom(), 14), { animate: true });
    }
  }, [latitude, longitude]);

  return (
    <div
      ref={containerRef}
      className={`${heightClass} w-full overflow-hidden rounded-xl border border-slate-300`}
      aria-label="Interactive issue location map"
    />
  );
}

/**
 * Read-only Leaflet + OpenStreetMap viewer for single or multiple complaint locations.
 */
export function IssuesMapViewer({
  points,
  heightClass = 'h-72',
  emptyMessage = 'No valid coordinates available for this view.',
}: {
  points: MapMarkerPoint[];
  heightClass?: string;
  emptyMessage?: string;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);

  const validPoints = points.filter((p) => isValidCoord(p.latitude, p.longitude));

  useEffect(() => {
    if (!containerRef.current || mapRef.current || validPoints.length === 0) return;

    const map = L.map(containerRef.current).setView(
      [validPoints[0].latitude, validPoints[0].longitude],
      validPoints.length === 1 ? 15 : 12,
    );
    L.tileLayer(TILE_URL, { attribution: TILE_ATTRIBUTION, maxZoom: 19 }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [validPoints.length > 0]);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerRef.current;
    if (!map || !group) return;

    group.clearLayers();
    const bounds: L.LatLngTuple[] = [];
    for (const pt of validPoints) {
      const marker = L.marker([pt.latitude, pt.longitude], { icon: PIN_ICON });
      const popupEl = document.createElement('div');
      const titleEl = document.createElement('strong');
      titleEl.textContent = pt.label;
      popupEl.appendChild(titleEl);
      if (pt.sublabel) {
        const subEl = document.createElement('div');
        subEl.style.fontSize = '12px';
        subEl.style.color = '#475569';
        subEl.textContent = pt.sublabel;
        popupEl.appendChild(subEl);
      }
      marker.bindPopup(popupEl).addTo(group);
      bounds.push([pt.latitude, pt.longitude]);
    }

    if (bounds.length === 1) {
      map.setView(bounds[0], 15);
    } else if (bounds.length > 1) {
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 15 });
    }
  }, [points, validPoints]);

  if (validPoints.length === 0) {
    return (
      <div
        className={`${heightClass} flex w-full items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 text-center text-sm text-slate-500`}
      >
        {emptyMessage}
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className={`${heightClass} w-full overflow-hidden rounded-xl border border-slate-300`}
      aria-label="Civic issues map"
    />
  );
}

export interface AnalyticsDensityCircle {
  id: string;
  latitude: number;
  longitude: number;
  count: number;
  pendingCount: number;
  resolvedCount: number;
  highCriticalCount: number;
  radiusMeters?: number;
  dominantCategory?: string | null;
  title: string;
}

/**
 * PostGIS server-aggregated density cell & DBSCAN hotspot Leaflet map.
 * Never dumps thousands of raw individual markers onto the browser.
 */
export function AnalyticsHotspotMap({
  items,
  mode,
  heightClass = 'h-96',
  emptyMessage = 'No geographic complaints match the current filters.',
}: {
  items: AnalyticsDensityCircle[];
  mode: 'density' | 'hotspots';
  heightClass?: string;
  emptyMessage?: string;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);

  const validItems = items.filter((item) => isValidCoord(item.latitude, item.longitude));

  useEffect(() => {
    if (!containerRef.current || mapRef.current || validItems.length === 0) return;

    const map = L.map(containerRef.current).setView(
      [validItems[0].latitude, validItems[0].longitude],
      validItems.length === 1 ? 13 : 11,
    );
    L.tileLayer(TILE_URL, { attribution: TILE_ATTRIBUTION, maxZoom: 19 }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [validItems.length > 0]);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerRef.current;
    if (!map || !group) return;

    group.clearLayers();
    const bounds: L.LatLngTuple[] = [];
    const maxCount = Math.max(1, ...validItems.map((i) => i.count));

    for (const item of validItems) {
      const ratio = item.count / maxCount;
      const severityRatio = item.count > 0 ? item.highCriticalCount / item.count : 0;
      const fillColor =
        severityRatio >= 0.4
          ? '#e11d48'
          : mode === 'hotspots'
            ? '#0284c7'
            : ratio >= 0.6
              ? '#d97706'
              : '#0d9488';

      const popupEl = document.createElement('div');
      popupEl.style.fontSize = '12px';
      popupEl.style.lineHeight = '1.45';
      const titleEl = document.createElement('strong');
      titleEl.textContent = item.title;
      popupEl.appendChild(titleEl);

      const statsEl = document.createElement('div');
      statsEl.style.marginTop = '4px';
      statsEl.style.color = '#334155';
      statsEl.textContent = `Total: ${item.count} · Pending: ${item.pendingCount} · Resolved: ${item.resolvedCount} · High/Critical: ${item.highCriticalCount}`;
      popupEl.appendChild(statsEl);

      if (item.dominantCategory) {
        const domEl = document.createElement('div');
        domEl.style.color = '#0f172a';
        domEl.textContent = `Top category: ${item.dominantCategory}`;
        popupEl.appendChild(domEl);
      }

      if (mode === 'hotspots' && item.radiusMeters) {
        const circle = L.circle([item.latitude, item.longitude], {
          radius: Math.max(120, item.radiusMeters),
          color: fillColor,
          weight: 2,
          fillColor,
          fillOpacity: 0.25,
        }).bindPopup(popupEl);
        circle.addTo(group);
      }

      const marker = L.circleMarker([item.latitude, item.longitude], {
        radius: 8 + Math.round(ratio * 16),
        color: '#0f1d35',
        weight: 1.5,
        fillColor,
        fillOpacity: mode === 'hotspots' ? 0.85 : 0.68,
      }).bindPopup(popupEl);
      marker.addTo(group);

      bounds.push([item.latitude, item.longitude]);
    }

    if (bounds.length === 1) {
      map.setView(bounds[0], 13);
    } else if (bounds.length > 1) {
      map.fitBounds(bounds, { padding: [40, 40], maxZoom: 14 });
    }
  }, [items, mode, validItems]);

  if (validItems.length === 0) {
    return (
      <div
        className={`${heightClass} flex w-full items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 text-center text-sm text-slate-500`}
      >
        {emptyMessage}
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className={`${heightClass} w-full overflow-hidden rounded-xl border border-slate-300`}
      aria-label={mode === 'hotspots' ? 'PostGIS hotspot clusters map' : 'PostGIS complaint density map'}
    />
  );
}
