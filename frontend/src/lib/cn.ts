import { clsx, type ClassValue } from 'clsx'

/** Assemble des classes conditionnelles. */
export function cn(...values: ClassValue[]): string {
  return clsx(values)
}
