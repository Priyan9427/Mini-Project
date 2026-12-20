/**
 * ViewErrorBoundary — React class-based error boundary for lazy-loaded views.
 *
 * Catches unhandled render errors inside the Suspense subtree so the
 * rest of the application remains usable when a single view crashes
 * (e.g. unexpected null, schema change, Plotly rendering failure).
 *
 * Usage:
 *   <ViewErrorBoundary>
 *     <Suspense fallback={<Loading />}>
 *       <SomeView />
 *     </Suspense>
 *   </ViewErrorBoundary>
 */
import React from 'react';

interface Props {
  children: React.ReactNode;
  /** Optional label shown in the error message to help identify which view failed. */
  viewLabel?: string;
}

interface State {
  hasError: boolean;
  errorMessage: string;
  errorId: string;
}

export class ViewErrorBoundary extends React.Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, errorMessage: '', errorId: '' };
  }

  static getDerivedStateFromError(error: unknown): State {
    const msg =
      error instanceof Error ? error.message : typeof error === 'string' ? error : 'Unknown render error';
    // Short correlation id for the error log
    const id = Math.random().toString(36).slice(2, 10).toUpperCase();
    return { hasError: true, errorMessage: msg, errorId: id };
  }

  componentDidCatch(error: unknown, info: React.ErrorInfo) {
    // Log to the browser console so developers can inspect the full stack.
    console.error(
      `[OceanX ViewErrorBoundary] Render error in "${this.props.viewLabel ?? 'view'}" [id=${this.state.errorId}]:`,
      error,
      info.componentStack,
    );
  }

  handleReset = () => {
    this.setState({ hasError: false, errorMessage: '', errorId: '' });
  };

  render() {
    if (!this.state.hasError) {
      return this.props.children;
    }

    return (
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-16">
        <div className="rounded-lg border border-red-200 bg-red-50 p-6">
          <div className="flex items-start gap-3">
            <span className="mt-0.5 shrink-0 text-red-500" aria-hidden="true">
              &#9888;
            </span>
            <div className="min-w-0 flex-1">
              <h2 className="text-sm font-semibold text-red-900">
                {this.props.viewLabel
                  ? `The "${this.props.viewLabel}" view encountered an error`
                  : 'This view encountered an unexpected error'}
              </h2>
              <p className="mt-1 text-xs text-red-700 font-mono break-all">
                {this.state.errorMessage}
              </p>
              <p className="mt-2 text-xs text-red-500">
                Error ID: <span className="font-mono">{this.state.errorId}</span>
                &nbsp;&mdash; check the browser console for the full stack trace.
              </p>
              <div className="mt-4 flex gap-3">
                <button
                  type="button"
                  onClick={this.handleReset}
                  className="inline-flex items-center rounded px-3 py-1.5 text-xs font-medium bg-red-100 text-red-800 hover:bg-red-200 focus:outline-none focus:ring-2 focus:ring-red-500 focus:ring-offset-1 transition-colors"
                >
                  Retry view
                </button>
                <button
                  type="button"
                  onClick={() => window.location.reload()}
                  className="inline-flex items-center rounded px-3 py-1.5 text-xs font-medium bg-white text-red-700 border border-red-200 hover:bg-red-50 focus:outline-none focus:ring-2 focus:ring-red-500 focus:ring-offset-1 transition-colors"
                >
                  Reload page
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }
}
