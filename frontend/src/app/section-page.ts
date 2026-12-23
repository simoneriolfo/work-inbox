import { Component, input } from '@angular/core';

@Component({
  selector: 'app-section-page',
  template: `
    <h1>{{ title() }}</h1>
    <section class="empty-state" aria-labelledby="empty-heading">
      <h2 id="empty-heading">{{ emptyTitle() }}</h2>
      <p>{{ description() }}</p>
    </section>
  `,
  styles: `
    h1 {
      margin: 0 0 1.5rem;
      font-size: clamp(2rem, 5vw, 3rem);
      letter-spacing: -0.045em;
      line-height: 1.12;
    }

    .empty-state {
      min-height: 14rem;
      display: grid;
      align-content: center;
      padding: clamp(1.5rem, 6vw, 3rem);
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 0.875rem;
      border-top: 3px solid var(--accent);
      box-shadow: var(--surface-shadow);
    }

    h2 {
      margin: 0 0 0.5rem;
      font-size: 1.25rem;
      letter-spacing: -0.025em;
    }

    p {
      max-width: 52ch;
      margin: 0;
      color: var(--muted);
    }
  `,
})
export class SectionPage {
  readonly title = input.required<string>();
  readonly emptyTitle = input.required<string>();
  readonly description = input.required<string>();
}
