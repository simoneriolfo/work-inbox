import { Temporal } from './api';

export function displayDate(temporal: Temporal | null, zone: string): string {
  if (!temporal) return '—';
  if (temporal.kind === 'date') {
    return new Intl.DateTimeFormat('it-IT', { dateStyle: 'medium', timeZone: 'UTC' }).format(
      new Date(temporal.value + 'T00:00:00Z'),
    );
  }
  return new Intl.DateTimeFormat('it-IT', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: zone,
  }).format(new Date(temporal.value));
}

export function localInput(temporal: Temporal | null, zone: string): string {
  if (!temporal) return '';
  if (temporal.kind === 'date') return temporal.value;

  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: zone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(new Date(temporal.value));
  const values = new Map(parts.map(({ type, value }) => [type, value]));
  return `${values.get('year')?.padStart(4, '0')}-${values.get('month')}-${values.get('day')}T${values.get('hour')}:${values.get('minute')}`;
}
