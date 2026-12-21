/**
 * Data-availability state types and request-failure utilities shared across
 * workflow surfaces. Extracted from DataStatePanel to satisfy the
 * react/only-export-components lint rule.
 */

export type DataState = 'AUTH_REQUIRED' | 'LOADING' | 'EMPTY' | 'SUCCESS' | 'ERROR' | 'FORBIDDEN';

export type DataFailureState = 'AUTH_REQUIRED' | 'FORBIDDEN' | 'ERROR';

/** HTTP status for ApiAuthError and AxiosError-compatible failures. */
export function getHttpStatus(error: unknown): number | null {
  if (!error || typeof error !== 'object') return null;
  const statusCode = (error as { statusCode?: unknown }).statusCode;
  if (typeof statusCode === 'number') return statusCode;
  const response = (error as { response?: { status?: unknown } }).response;
  if (response && typeof response.status === 'number') return response.status;
  return null;
}

/**
 * Classify a failed request without collapsing authentication or authorization
 * failures into a generic error or, worse, into an empty result.
 */
export function classifyRequestFailure(error: unknown): DataFailureState {
  const status = getHttpStatus(error);
  if (status === 401) return 'AUTH_REQUIRED';
  if (status === 403) return 'FORBIDDEN';
  return 'ERROR';
}
