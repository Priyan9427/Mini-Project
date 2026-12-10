import React, { Suspense } from 'react';
import type { Config, Data, Layout } from 'plotly.js';

const LazyPlotlyChart = React.lazy(() => import('./PlotlyChartImpl'));

export interface PlotlyChartProps {
  data: Data[];
  layout?: Partial<Layout>;
  config?: Partial<Config>;
  style?: React.CSSProperties;
  className?: string;
}

/**
 * Lazy Plotly boundary.
 *
 * The chart runtime (`plotly.js-dist-min`, several megabytes) is code-split into a
 * separate chunk and fetched only when a view actually renders a chart. The fallback
 * preserves the chart's reserved height to avoid layout shift.
 */
export const PlotlyChart: React.FC<PlotlyChartProps> = (props) => (
  <div
    className={`w-full overflow-hidden ${props.className ?? ''}`}
    style={{ minHeight: '280px' }}
    data-testid="plotly-chart-suspense"
  >
    <Suspense
      fallback={
        <div
          className="flex items-center justify-center text-xs font-mono text-slate-500"
          style={{ width: '100%', height: '280px' }}
        >
          Loading chart runtime...
        </div>
      }
    >
      <LazyPlotlyChart {...props} />
    </Suspense>
  </div>
);
