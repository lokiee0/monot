export function availableSlots(day: Date, zone?: string) {
  return [];
}

export function canCancelFree(start: Date, now: Date) {
  return start.getTime() - now.getTime() >= 12 * 3600 * 1000;
}
