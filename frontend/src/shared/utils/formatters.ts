// Owner: Shared | Module: Frontend Formatters

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/**
 * Format numeric values into Indian Rupee shorthand (lakhs / crores) or en-IN grouping.
 */
export function formatINR(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === "") {
    return "Not available";
  }
  const num = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(num)) {
    return "Not available";
  }

  const sign = num < 0 ? "-" : "";
  const abs = Math.abs(num);

  if (abs >= 1_00_00_000) {
    const cr = abs / 1_00_00_000;
    const formatted = Number.isInteger(cr) || Math.abs(cr - Math.round(cr)) < 0.05
      ? cr.toFixed(cr >= 10 ? 0 : 1).replace(/\.0$/, "")
      : cr.toFixed(1);
    return `${sign}₹${formatted} Cr`;
  }
  if (abs >= 1_00_000) {
    const lakhs = abs / 1_00_000;
    const formatted = Math.abs(lakhs - Math.round(lakhs)) < 0.05
      ? Math.round(lakhs).toString()
      : lakhs.toFixed(1);
    return `${sign}₹${formatted} L`;
  }
  return `${sign}₹${new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(abs)}`;
}

/**
 * Format percentages with 1 decimal place only when needed.
 */
export function formatPercent(value: number | null | undefined, includePlus = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "Not available";
  }
  const rounded = Math.round(value * 10) / 10;
  const text = Number.isInteger(rounded) ? `${rounded}` : rounded.toFixed(1);
  const prefix = includePlus && rounded > 0 ? "+" : "";
  return `${prefix}${text}%`;
}

/**
 * Format date strings as "11 Dec 2026".
 */
export function formatDate(input: string | Date | null | undefined): string {
  if (!input) return "Not available";
  const date = input instanceof Date ? input : new Date(input);
  if (Number.isNaN(date.getTime())) return "Not available";
  return `${date.getDate()} ${MONTHS[date.getMonth()]} ${date.getFullYear()}`;
}

/**
 * Format relative time for activity feeds (e.g. "2 days ago").
 */
export function formatRelativeTime(input: string | Date | null | undefined): string {
  if (!input) return "Unknown time";
  const date = input instanceof Date ? input : new Date(input);
  if (Number.isNaN(date.getTime())) return "Unknown time";

  const diffSeconds = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSeconds < 60) return "just now";
  const minutes = Math.floor(diffSeconds / 60);
  if (minutes < 60) return `${minutes} minute${minutes === 1 ? "" : "s"} ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} hour${hours === 1 ? "" : "s"} ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days} day${days === 1 ? "" : "s"} ago`;
  return formatDate(date);
}

/**
 * Format integer counts using Indian digit grouping.
 */
export function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "0";
  }
  return new Intl.NumberFormat("en-IN").format(value);
}
