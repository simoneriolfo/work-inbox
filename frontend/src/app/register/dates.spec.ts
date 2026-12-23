import { displayDate, localInput } from './dates';

describe('Task dates', () => {
  it('keeps date-only deadlines on the same calendar day regardless of the zone', () => {
    const date = { kind: 'date', value: '2026-12-27' } as const;
    expect(localInput(date, 'Pacific/Honolulu')).toBe('2026-12-27');
    expect(displayDate(date, 'Pacific/Honolulu')).toContain('27 dic');
  });

  it('uses the configured zone for instants, including daylight saving time', () => {
    const winter = { kind: 'datetime', value: '2026-12-26T23:30:00+00:00' } as const;
    const summer = { kind: 'datetime', value: '2026-07-26T22:30:00+00:00' } as const;
    expect(localInput(winter, 'Europe/Rome')).toBe('2026-12-27T00:30');
    expect(localInput(summer, 'Europe/Rome')).toBe('2026-07-27T00:30');
    expect(displayDate(winter, 'Europe/Rome')).toContain('27 dic');
  });
});
