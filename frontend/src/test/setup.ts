import React from 'react';
import '@testing-library/jest-dom/vitest';
import { vi } from 'vitest';

if (typeof URL.createObjectURL !== 'function') {
  URL.createObjectURL = vi.fn(() => 'blob:mock-object-url');
}
if (typeof URL.revokeObjectURL !== 'function') {
  URL.revokeObjectURL = vi.fn();
}

vi.mock('../components/PlotlyChart', () => ({
  PlotlyChart: ({ layout }: { layout?: { title?: { text?: string } } }) =>
    React.createElement('div', { 'data-testid': 'plotly-mock' }, layout?.title?.text || 'PlotlyChart'),
}));
