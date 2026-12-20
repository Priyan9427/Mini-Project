import React from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';

const Plot = createPlotlyComponent(Plotly);

export interface PlotlyChartProps {
  data: Plotly.Data[];
  layout?: Partial<Plotly.Layout>;
  config?: Partial<Plotly.Config>;
  style?: React.CSSProperties;
  className?: string;
}

/**
 * Heavy implementation module.
 *
 * `plotly.js-dist-min` is imported here and only loaded through the lazy wrapper in
 * `PlotlyChart.tsx`, which keeps the ~5 MB charting runtime in its own chunk instead
 * of the initial application bundle.
 */
const PlotlyChartImpl: React.FC<PlotlyChartProps> = ({
  data,
  layout = {},
  config = {},
  style = { width: '100%', height: '100%' },
  className = '',
}) => {
  const mergedLayout: Partial<Plotly.Layout> = {
    autosize: true,
    paper_bgcolor: 'transparent',
    plot_bgcolor: '#0f172a',
    font: {
      color: '#94a3b8',
      family: 'Inter, ui-sans-serif, system-ui, sans-serif',
      size: 12,
    },
    margin: { l: 48, r: 24, t: 36, b: 40 },
    ...layout,
  };

  const mergedConfig: Partial<Plotly.Config> = {
    responsive: true,
    displayModeBar: true,
    displaylogo: false,
    ...config,
  };

  return (
    <div className={`w-full overflow-hidden ${className}`} style={{ minHeight: '280px' }}>
      <Plot
        data={data}
        layout={mergedLayout}
        config={mergedConfig}
        style={style}
        useResizeHandler={true}
      />
    </div>
  );
};

export default PlotlyChartImpl;
