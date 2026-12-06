/** The Christmas season runs from 1 December to 6 January (Epiphany), both included. */
export function isChristmasSeason(date: Date): boolean {
  const month = date.getMonth();
  return month === 11 || (month === 0 && date.getDate() <= 6);
}
