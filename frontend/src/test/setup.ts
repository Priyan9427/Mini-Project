import React from 'react';
import { configure } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { vi } from 'vitest';

// Route views are lazy-loaded and the full suite creates eight jsdom
// environments. A cold lazy-route render can exceed Testing Library's 1s
// default even though every query resolves; keep the assertions unchanged and
// give asynchronous UI updates a deterministic 3s window.
configure({ asyncUtilTimeout: 3000 });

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
