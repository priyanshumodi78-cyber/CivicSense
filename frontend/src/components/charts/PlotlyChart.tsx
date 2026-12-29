import { useEffect, useRef } from 'react';
import Plotly, { type Config, type Data, type Layout } from 'plotly.js-dist-min';

export interface PlotlyChartProps {
  data: Data[];
  layout?: Partial<Layout>;
  config?: Partial<Config>;
  height?: number;
  ariaLabel: string;
}

const DEFAULT_CONFIG: Partial<Config> = {
  responsive: true,
  displaylogo: false,
  modeBarButtonsToRemove: [
    'lasso2d',
    'select2d',
    'autoScale2d',
    'hoverClosestCartesian',
    'hoverCompareCartesian',
  ],
};

/**
 * Lightweight, React-19-compatible Plotly wrapper using Plotly.react and ResizeObserver.
 * Keeps animations off and cleans up DOM/listeners cleanly on unmount.
 */
export function PlotlyChart({
  data,
  layout,
  config,
  height = 280,
  ariaLabel,
}: PlotlyChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const mergedLayout: Partial<Layout> = {
      autosize: true,
      height,
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: {
        family: 'Inter, system-ui, -apple-system, sans-serif',
        color: '#1e293b',
        size: 12,
      },
      margin: { t: 24, r: 16, b: 44, l: 48 },
      transition: { duration: 0 },
      ...layout,
    };

    const mergedConfig: Partial<Config> = {
      ...DEFAULT_CONFIG,
      ...config,
    };

    void Plotly.react(el, data, mergedLayout, mergedConfig);

    const observer = new ResizeObserver(() => {
      if (el.offsetWidth > 0) {
        Plotly.Plots.resize(el);
      }
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
    };
  }, [data, layout, config, height]);

  useEffect(() => {
    const el = containerRef.current;
    return () => {
      if (el) {
        Plotly.purge(el);
      }
    };
  }, []);

  return (
    <div
      ref={containerRef}
      role="img"
      aria-label={ariaLabel}
      className="w-full"
      style={{ minHeight: `${height}px` }}
    />
  );
}
