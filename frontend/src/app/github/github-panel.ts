import { Component, inject, signal } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { apiError, RegisterApi } from '../register/api';

interface Run {
  mode: string;
  repository: string;
  criterion: string;
  last_success: string | null;
  retry_at: string | null;
  error: string | null;
  scanned: number;
  proposals: number;
}

@Component({
  selector: 'app-github-panel',
  imports: [RouterLink],
  template: `
    <section class="panel" aria-labelledby="github-heading">
      <div class="section-head">
        <h2 id="github-heading">GitHub in sola lettura</h2>
        <span class="tag">Simulazione</span>
      </div>
      <p class="muted">
        Repository di prova work-inbox-fixture/atlas. La lettura reale si avvia solo dal terminale
        per un repository autorizzato.
      </p>
      <label
        >Criterio
        <select #filter [disabled]="busy()">
          <option value="repo">Tutto il repository di prova</option>
          <option value="assigned">Assegnate al collaudatore</option>
          <option value="mentioned">Menzioni del collaudatore</option>
        </select></label
      >
      @if (notice()) {
        <p role="status">{{ notice() }}</p>
      }
      @if (error()) {
        <p class="error" role="alert">{{ error() }}</p>
      }
      <div class="actions">
        <button
          type="button"
          class="button primary"
          [disabled]="busy()"
          (click)="simulate('normal', filter.value)"
        >
          Sincronizza GitHub sintetico
        </button>
        <button
          type="button"
          class="button"
          [disabled]="busy()"
          (click)="simulate('closed', filter.value)"
        >
          Simula chiusura issue
        </button>
        <button
          type="button"
          class="button"
          [disabled]="busy()"
          (click)="simulate('access', filter.value)"
        >
          Simula accesso negato
        </button>
        <a routerLink="/inbox">Vai all’Inbox</a>
      </div>
      @if (runs.error()) {
        <p class="error" role="alert">{{ apiError(runs.error()) }}</p>
        <button type="button" class="button" (click)="runs.reload()">Riprova stato</button>
      }
      @if (runs.hasValue()) {
        @for (run of runs.value().rows; track run.mode + run.repository + run.criterion + $index) {
          <p>
            <strong>{{ run.repository }}</strong> ·
            {{ run.mode === 'mock' ? 'Simulazione' : 'Reale' }} · {{ run.scanned }} esaminati ·
            {{ run.proposals }} nuove proposte.
            {{ run.last_success ? 'Ultimo successo disponibile' : 'Mai sincronizzato' }}
          </p>
          @if (run.last_success) {
            <p class="muted">Ultimo successo {{ localTime(run.last_success) }}</p>
          }
          @if (run.error) {
            <p class="error">{{ githubError(run.error) }}</p>
          }
          @if (run.retry_at) {
            <p class="muted">Riprova dopo {{ localTime(run.retry_at) }}</p>
          }
        } @empty {
          <p class="muted">Nessuna sincronizzazione GitHub.</p>
        }
      }
    </section>
  `,
})
export class GithubPanel {
  private readonly api = inject(RegisterApi);
  protected readonly runs = rxResource({
    stream: () => this.api.get<{ rows: Run[] }>('/sources/github'),
  });
  protected readonly busy = signal(false);
  protected readonly notice = signal('');
  protected readonly error = signal('');
  protected readonly apiError = apiError;

  protected githubError(code: string): string {
    if (code === 'github_access_denied')
      return 'Accesso al repository negato o repository non disponibile.';
    if (code === 'github_rate_limit') return 'Quota GitHub raggiunta.';
    return 'Sincronizzazione GitHub interrotta. Il cursore precedente è conservato.';
  }

  protected localTime(iso: string): string {
    const settings = this.api.settings;
    return new Intl.DateTimeFormat('it-IT', {
      dateStyle: 'short',
      timeStyle: 'medium',
      timeZone: settings.hasValue() ? settings.value().timezone : 'Europe/Rome',
    }).format(new Date(iso));
  }

  protected async simulate(scenario: string, criterion: string): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.notice.set('');
    try {
      const result = await this.api.write<Run>('POST', '/sources/github/simulate', {
        scenario,
        criterion,
      });
      this.notice.set(`Sincronizzazione completata. Nuove proposte: ${result.proposals}.`);
    } catch (error) {
      this.error.set(apiError(error));
    } finally {
      this.runs.reload();
      this.busy.set(false);
    }
  }
}
