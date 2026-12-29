import { lazy, Suspense, type ComponentProps } from 'react';

import type {
  AnalyticsHotspotMap,
  IssuesMapViewer,
  LocationPickerMap,
} from '@/components/map/LeafletMap';

const LazyLocationPicker = lazy(() =>
  import('@/components/map/LeafletMap').then((mod) => ({
    default: mod.LocationPickerMap,
  })),
);

const LazyIssuesViewer = lazy(() =>
  import('@/components/map/LeafletMap').then((mod) => ({
    default: mod.IssuesMapViewer,
  })),
);

const LazyAnalyticsHotspot = lazy(() =>
  import('@/components/map/LeafletMap').then((mod) => ({
    default: mod.AnalyticsHotspotMap,
  })),
);

function MapFallback({ heightClass = 'h-72' }: { heightClass?: string }) {
  return (
    <div
      className={`${heightClass} flex w-full animate-pulse items-center justify-center rounded-xl border border-slate-200 bg-slate-100 text-sm text-slate-500`}
      aria-busy="true"
    >
      Loading OpenStreetMap…
    </div>
  );
}

export function LazyLocationPickerMap(props: ComponentProps<typeof LocationPickerMap>) {
  return (
    <Suspense fallback={<MapFallback heightClass={props.heightClass} />}>
      <LazyLocationPicker {...props} />
    </Suspense>
  );
}

export function LazyIssuesMapViewer(props: ComponentProps<typeof IssuesMapViewer>) {
  return (
    <Suspense fallback={<MapFallback heightClass={props.heightClass} />}>
      <LazyIssuesViewer {...props} />
    </Suspense>
  );
}

export function LazyAnalyticsHotspotMap(props: ComponentProps<typeof AnalyticsHotspotMap>) {
  return (
    <Suspense fallback={<MapFallback heightClass={props.heightClass} />}>
      <LazyAnalyticsHotspot {...props} />
    </Suspense>
  );
}
