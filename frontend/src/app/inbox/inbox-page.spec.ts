import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { InboxPage } from './inbox-page';
import { Proposal } from './models';

const row: Proposal = {
  id: 21,
  status: 'pending',
  source: {
    id: 1,
    revision: 1,
    kind: 'email',
    reference: 'Riferimento sintetico',
    subject: 'Demo',
    excerpt: 'Contenuto sintetico',
    source_date: '2026-12-23T09:00:00Z',
    state: 'classified',
    classification: 'action_required',
    provider: 'mock',
    retryable: false,
  },
  proposal: {
    action_kind: 'create_task',
    title: 'Esempio sintetico',
    description: '<strong>Testo semplice</strong>',
    due_at: '2026-12-24',
    due_precision: 'date',
    priority_suggested: 'P1',
    evidence: 'Richiesta sintetica',
    confidence: 'medium',
    ambiguities: [],
  },
  linked_task_id: null,
  suggestions: [],
  events: [],
};

describe('Inbox review', () => {
  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [InboxPage],
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
  });

  afterEach(() => TestBed.inject(HttpTestingController).verify());

  it('renders source text safely and sends only the title, priority and date confirmed in the form', async () => {
    const fixture = TestBed.createComponent(InboxPage);
    const host: HTMLElement = fixture.nativeElement;
    const http = TestBed.inject(HttpTestingController);
    fixture.detectChanges();
    TestBed.tick();
    http.expectOne('/api/config').flush({ timezone: 'Europe/Rome' });
    http.expectOne('/api/inbox/provider').flush({ name: 'mock', available: true });
    http.expectOne('/api/inbox/revisions').flush([row.source]);
    http.expectOne((req) => req.url === '/api/inbox').flush({ total: 1, items: [row] });
    await fixture.whenStable();

    const proposal = host.querySelector('article');
    expect(proposal?.textContent).toContain('<strong>Testo semplice</strong>');
    expect(proposal?.querySelector('.plain-text strong')).toBeNull();
    expect(proposal?.textContent).toContain('24 dic');

    const review = [...host.querySelectorAll('button')].find(
      (button) => button.textContent?.trim() === 'Rivedi e accetta',
    );
    review?.click();
    fixture.detectChanges();
    TestBed.tick();
    http.expectOne('/api/projects').flush([]);
    await fixture.whenStable();

    const form = host.querySelector('form')!;
    const title = form.querySelector<HTMLInputElement>('input[name=title]')!;
    title.value = 'Titolo verificato';
    expect(form.querySelector<HTMLInputElement>('input[name=due_at]')?.value).toBe('');
    expect(form.querySelector<HTMLSelectElement>('select[name=priority]')?.value).toBe('P2');
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

    const request = http.expectOne('/api/inbox/21/accept');
    expect(request.request.headers.get('X-Work-Inbox')).toBe('1');
    expect(request.request.body).toMatchObject({
      title: 'Titolo verificato',
      priority: 'P2',
      due_at: null,
    });
    request.flush({ status: 'accepted', task_id: 1 });
    await new Promise<void>((resolve) => setTimeout(resolve, 0));
    TestBed.tick();
    http.expectOne((req) => req.url === '/api/inbox').flush({ total: 0, items: [] });
    http.expectOne('/api/inbox/revisions').flush([row.source]);
    await fixture.whenStable();
    expect(host.querySelector('.feedback')?.textContent).toContain('Attività creata');
  });
});
