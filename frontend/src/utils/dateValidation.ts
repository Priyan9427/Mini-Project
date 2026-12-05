/**
 * Shared calendar-date validation helpers.
 *
 * Both the experiment configuration form and the multisource ingestion form
 * accept `YYYY-MM-DD` inputs, so the validator lives in one place to keep the
 * accepted format identical across the SPA.
 */

export function isValidIsoCalendarDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [yStr, mStr, dStr] = value.split('-');
  const y = Number(yStr);
  const m = Number(mStr);
  const d = Number(dStr);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
}
