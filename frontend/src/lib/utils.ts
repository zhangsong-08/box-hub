/**
 * Merge CSS class names.
 * Simple implementation without external dependencies.
 */
export function cn(...classes: any[]): string {
  return classes.filter(Boolean).join(" ");
}
