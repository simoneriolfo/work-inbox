import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, inject, signal } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { apiError, RegisterApi } from '../register/api';
import { displayDate } from '../register/dates';

type Scope = 'channel' | 'chat';
type Scenario = 'normal' | 'edit' | 'access' | 'quota';

interface Run {
  scope: Scope;
  last_success: string | null;
  retry_at: string | null;
  error: string | null;
  scanned: number;
  proposals: number;
}

@Component({
  selector: 'app-teams-panel',
  imports: [RouterLink],
  templateUrl: './teams-panel.html',
})
export class TeamsPanel {
  private readonly api = inject(RegisterApi);
  protected readonly status = rxResource({
    stream: () => this.api.get<{ real_available: boolean; rows: Run[] }>('/sources/teams'),
  });
  protected readonly scope = signal<Scope>('channel');
  protected readonly run = computed(() =>
    this.status.hasValue()
      ? this.status.value().rows.find((row) => row.scope === this.scope())
      : undefined,
  );
  protected readonly busy = signal(false);
  protected readonly error = signal('');
  protected readonly apiError = apiError;

  protected savedError(detail: string): string {
    return apiError(new HttpErrorResponse({ error: { detail } }));
  }

  protected choose(value: string): void {
    this.scope.set(value === 'chat' ? 'chat' : 'channel');
    this.error.set('');
  }

  protected format(value: string | null): string {
    if (!value) return '—';
    const zone = this.api.settings.hasValue() ? this.api.settings.value().timezone : 'Europe/Rome';
    return displayDate({ kind: 'datetime', value }, zone);
  }

  protected async simulate(scenario: Scenario): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    try {
      await this.api.write<Run>('POST', '/sources/teams/simulate', {
        scope: this.scope(),
        scenario,
      });
    } catch (error) {
      this.error.set(apiError(error));
    } finally {
      this.status.reload();
      this.busy.set(false);
    }
  }
}
