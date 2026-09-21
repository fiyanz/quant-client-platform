/**
 * Format a UTC date string or Date object into Western Indonesian Time (WIB / UTC+7).
 */
export function formatWIB(utcDateStr: string | null | undefined, includeSeconds = true): string {
  if (!utcDateStr) return '-';
  try {
    const isoString = utcDateStr.endsWith('Z') || utcDateStr.includes('+')
      ? utcDateStr
      : `${utcDateStr}Z`;
    const date = new Date(isoString);

    if (isNaN(date.getTime())) return utcDateStr;

    return new Intl.DateTimeFormat('id-ID', {
      timeZone: 'Asia/Jakarta',
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      second: includeSeconds ? '2-digit' : undefined,
      hour12: false,
    }).format(date) + ' WIB';
  } catch {
    return utcDateStr;
  }
}

export function formatTimeOnlyWIB(utcDateStr: string | null | undefined): string {
  if (!utcDateStr) return '-';
  try {
    const isoString = utcDateStr.endsWith('Z') || utcDateStr.includes('+')
      ? utcDateStr
      : `${utcDateStr}Z`;
    const date = new Date(isoString);
    if (isNaN(date.getTime())) return utcDateStr;

    return new Intl.DateTimeFormat('id-ID', {
      timeZone: 'Asia/Jakarta',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    }).format(date) + ' WIB';
  } catch {
    return utcDateStr;
  }
}
