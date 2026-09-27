/**
 * License keys are credentials, not labels. They are shown masked by default so
 * that a shared screen or a screenshot into a chat does not hand over every live
 * key at once. Copy still moves the full value, so nothing operational changes.
 *
 * This is display-only. `GET /admin/licenses` still returns the real key in its
 * JSON payload, so devtools or a proxy can still see everything; what it stops
 * is shoulder-surfing and accidental disclosure. Actually not sending the key at
 * all would be a backend change.
 */

// sk_live_ + sk_test_ are the two prefixes the codebase generates. The character
// class is what secrets.token_urlsafe() can produce.
const LICENSE_KEY_PATTERN = /\bsk_(?:live|test)_[A-Za-z0-9_-]{8,}/g;

// Fixed width on purpose: sizing the mask to the real key would leak its length.
const MASK = '•'.repeat(12);

/**
 * Keep the prefix plus four more characters, so an operator can still tell which
 * key they are looking at, and hide the rest. `sk_live_` is 8 characters, which
 * puts the visible run at 12.
 */
export function maskLicenseKey(key: string | null | undefined): string {
  if (!key) return '-';
  if (key.length <= 12) return key;
  return `${key.slice(0, 12)}${MASK}`;
}

/**
 * Mask keys embedded in free text. Audit-log details are sentences like
 * "Renewed key sk_live_… for +1 monthly", so masking a whole field would destroy
 * the record; only the key itself is replaced.
 */
export function maskKeysInText(text: string | null | undefined): string {
  if (!text) return '';
  return text.replace(LICENSE_KEY_PATTERN, (match) => maskLicenseKey(match));
}
