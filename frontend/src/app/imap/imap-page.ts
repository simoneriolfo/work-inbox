import { Component, computed, inject, signal } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { GithubPanel } from '../github/github-panel';
import { SchedulePanel } from '../mvp/schedule-panel';
import { apiError, RegisterApi } from '../register/api';
import { TeamsPanel } from '../teams/teams-panel';
import { displayDate } from '../register/dates';

interface SourceStatus {
  enabled: boolean;
  last_attempt: string | null;
  last_success: string | null;
  retry_at: string | null;
  error: string | null;
  scanned: number;
  imported: number;
  proposals: number;
  more: boolean;
}

@Component({
  selector: 'app-imap-page',
  imports: [RouterLink, SchedulePanel, GithubPanel, TeamsPanel],
  templateUrl: './imap-page.html',
})
export class ImapPage {
  private readonly api = inject(RegisterApi);
  protected readonly source = rxResource({
    stream: () => this.api.get<SourceStatus>('/sources/imap'),
  });
  protected readonly real = rxResource({
    stream: () =>
      this.api.get<{
        state: 'running' | 'ok' | 'error';
        last_attempt: string;
        last_success: string | null;
        scanned: number;
        imported: number;
        proposals: number;
      } | null>('/sources/imap/real'),
  });
  protected readonly busy = signal(false);
  protected readonly error = signal('');
  protected readonly notice = signal('');
  protected readonly apiError = apiError;
  protected readonly zone = computed(() =>
    this.api.settings.hasValue() ? this.api.settings.value().timezone : 'Europe/Rome',
  );

  protected format(value: string | null): string {
    return value ? displayDate({ kind: 'datetime', value }, this.zone()) : '—';
  }

  protected async update(enabled?: boolean): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.notice.set('');
    try {
      const result =
        enabled === undefined
          ? await this.api.write<SourceStatus>('POST', '/sources/imap/sync', {})
          : await this.api.write<SourceStatus>('PATCH', '/sources/imap', { enabled });
      this.source.set(result);
      this.notice.set(
        enabled === undefined
          ? 'Sincronizzazione simulata completata.'
          : enabled
            ? 'Simulazione attivata.'
            : 'Simulazione disattivata.',
      );
    } catch (error) {
      this.error.set(apiError(error));
      this.source.reload();
    } finally {
      this.busy.set(false);
    }
  }
}
