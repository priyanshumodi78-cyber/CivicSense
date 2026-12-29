import { lazy, Suspense } from 'react';

import type { PlotlyChartProps } from '@/components/charts/PlotlyChart';

const LazyPlotly = lazy(() =>
  import('@/components/charts/PlotlyChart').then((mod) => ({
    default: mod.PlotlyChart,
  })),
);

export function LazyPlotlyChart(props: PlotlyChartProps) {
  const height = props.height ?? 280;
  return (
    <Suspense
      fallback={
        <div
          className="flex w-full animate-pulse items-center justify-center rounded-xl border border-slate-100 bg-slate-50 text-xs text-slate-400"
          style={{ height: `${height}px` }}
          aria-busy="true"
        >
          Loading chart…
        </div>
      }
    >
      <LazyPlotly {...props} />
    </Suspense>
  );
}
