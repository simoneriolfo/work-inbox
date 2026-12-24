import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router, withComponentInputBinding } from '@angular/router';

import { App } from './app';
import { routes } from './app.routes';

describe('Work Inbox', () => {
  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [App],
      providers: [
        provideRouter(routes, withComponentInputBinding()),
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    });
  });

  afterEach(() => {
    TestBed.inject(HttpTestingController).verify();
  });

  it('navigates through the main sections and identifies the current page', async () => {
    const fixture = TestBed.createComponent(App);
    const host: HTMLElement = fixture.nativeElement;
    TestBed.inject(HttpTestingController).expectOne('/health').flush({ status: 'ok' });
    fixture.detectChanges();

    const links = Array.from(host.querySelectorAll('nav a'));
    expect(links.map((link) => link.textContent?.trim())).toEqual([
      'Dashboard',
      'Settimana',
      'Inbox',
      'Attività',
      'Progetti',
      'Impostazioni',
    ]);

    const router = TestBed.inject(Router);
    for (const link of links) {
      await router.navigateByUrl(link.getAttribute('href')!);
      fixture.detectChanges();
      TestBed.tick();
      for (const request of TestBed.inject(HttpTestingController).match((req) =>
        req.url.startsWith('/api/'),
      )) {
        const responses: Record<string, unknown> = {
          '/api/sources/github': { rows: [] },
          '/api/sources/teams': { real_available: false, rows: [] },
          '/api/sources/imap/real': null,
          '/api/sources/imap': { enabled: false, last_success: null },
          '/api/config': { timezone: 'Europe/Rome' },
          '/api/inbox': { items: [], total: 0 },
          '/api/inbox/provider': { name: 'mock', available: true },
          '/api/inbox/revisions': [],
          '/api/settings/mvp': { enabled: false, morning: '09:00', evening: '18:00' },
          '/api/briefings/today': {
            current: {
              timezone: 'Europe/Rome',
              today: '2026-12-24',
              counts: { todo: 0, in_progress: 0, waiting: 0, done: 0, cancelled: 0 },
              overdue: 0,
              due_today: 0,
              focus: [],
              waiting: [],
              follow_ups: [],
              pending: 0,
              new_items: 0,
              imap: { state: 'disabled', last_success: null },
            },
            drafts: [],
          },
          '/api/reports/weekly': {
            timezone: 'Europe/Rome',
            week_start: '2026-12-21',
            days: [],
            workload: {
              estimated_minutes: 0,
              missing_estimates: 0,
              actual_minutes: 0,
              missing_actual: 0,
            },
            totals: { new: 0, completed: 0, blocked: 0, open: 0 },
            projects: [],
            history: [],
            history_total: 0,
            priority: [],
            blocks: [],
            sources: [],
          },
          '/api/tasks': { items: [], total: 0 },
          '/api/projects': [],
          '/api/labels': [],
        };
        expect(request.request.url in responses).toBe(true);
        request.flush(responses[request.request.url] as object);
      }
      await fixture.whenStable();
      expect(host.querySelector('h1')?.textContent?.trim()).toBe(
        link.textContent?.trim() === 'Dashboard' ? 'Dashboard Oggi' : link.textContent?.trim(),
      );
      expect(link.getAttribute('aria-current')).toBe('page');
      expect(host.querySelector('main h2')?.textContent?.trim()).toBeTruthy();
    }

    expect(host.querySelector('[role=status]')?.textContent).toContain('Backend disponibile');
  });

  it('shows when the backend is unavailable', async () => {
    const fixture = TestBed.createComponent(App);
    const host: HTMLElement = fixture.nativeElement;
    fixture.detectChanges();
    expect(host.querySelector('[role=status]')?.textContent).toContain('Verifica del backend');

    TestBed.inject(HttpTestingController)
      .expectOne('/health')
      .flush(
        { detail: 'database_unavailable' },
        { status: 503, statusText: 'Service Unavailable' },
      );
    await fixture.whenStable();
    expect(host.querySelector('[role=status]')?.textContent).toContain('Backend non disponibile');
  });
});
