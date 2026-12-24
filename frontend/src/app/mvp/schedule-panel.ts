import { Component, inject, signal } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';

import { apiError, numberField, RegisterApi, stringField } from '../register/api';

interface Config {
  enabled: boolean;
  morning: string;
  evening: string;
  sync_minutes: number | null;
  briefing_days: number | null;
  backup_days: number | null;
  error: boolean;
}

@Component({
  selector: 'app-schedule-panel',
  template: `
    <section class="panel" aria-labelledby="schedule-heading">
      <h2 id="schedule-heading">Pianificazione e conservazione</h2>
      <p class="muted">
        Le bozze sono generate nei giorni feriali nel fuso dell’app, mentre il backend è in
        esecuzione.
      </p>
      @if (error()) {
        <p class="error" role="alert">{{ error() }}</p>
      }
      @if (saved()) {
        <p role="status">Impostazioni salvate.</p>
      }
      @if (settings.isLoading()) {
        <p role="status">Caricamento…</p>
      }
      @if (settings.error()) {
        <p class="error" role="alert">{{ apiError(settings.error()) }}</p>
        <button type="button" class="button" (click)="settings.reload()">Riprova</button>
      }
      @if (settings.hasValue()) {
        @let config = settings.value();
        @if (config.error) {
          <p class="error" role="alert">Ultimo controllo dello scheduler non riuscito.</p>
        }
        <form (submit)="save($event)">
          <div class="form-grid">
            <label
              >Scheduler
              <select name="enabled">
                <option value="no" [selected]="!config.enabled">Disattivato</option>
                <option value="yes" [selected]="config.enabled">Attivato</option>
              </select></label
            >
            <label
              >Bozza mattutina <input name="morning" type="time" required [value]="config.morning"
            /></label>
            <label
              >Bozza serale <input name="evening" type="time" required [value]="config.evening"
            /></label>
            <label
              >Sincronizzazione IMAP simulata (minuti)
              <input
                name="sync_minutes"
                type="number"
                min="5"
                max="1440"
                [value]="config.sync_minutes ?? ''"
              />
            </label>
            <label
              >Conservazione bozze (giorni)
              <input
                name="briefing_days"
                type="number"
                min="1"
                max="3650"
                [value]="config.briefing_days ?? ''"
              />
            </label>
            <label
              >Conservazione backup (giorni)
              <input
                name="backup_days"
                type="number"
                min="1"
                max="3650"
                [value]="config.backup_days ?? ''"
              />
            </label>
          </div>
          <p class="muted">
            Lascia vuoto per disabilitare la sincronizzazione automatica o conservare i dati senza
            scadenza. La rimozione dei backup richiede il comando locale esplicito.
          </p>
          <button type="submit" class="button primary" [disabled]="busy()">
            Salva impostazioni
          </button>
        </form>
      }
    </section>
  `,
})
export class SchedulePanel {
  private readonly api = inject(RegisterApi);
  protected readonly settings = rxResource({ stream: () => this.api.get<Config>('/settings/mvp') });
  protected readonly error = signal('');
  protected readonly saved = signal(false);
  protected readonly busy = signal(false);
  protected readonly apiError = apiError;

  protected async save(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    if (this.busy()) return;
    this.busy.set(true);
    this.saved.set(false);
    this.error.set('');
    const form = new FormData(event.currentTarget as HTMLFormElement);
    const morning = stringField(form, 'morning');
    const evening = stringField(form, 'evening');
    try {
      if (morning >= evening) {
        this.error.set('L’orario mattutino deve precedere quello serale.');
        return;
      }
      this.settings.set(
        await this.api.write<Config>('PATCH', '/settings/mvp', {
          enabled: stringField(form, 'enabled') === 'yes',
          morning,
          evening,
          sync_minutes: numberField(form, 'sync_minutes'),
          briefing_days: numberField(form, 'briefing_days'),
          backup_days: numberField(form, 'backup_days'),
        }),
      );
      this.saved.set(true);
    } catch (error) {
      this.error.set(apiError(error));
    } finally {
      this.busy.set(false);
    }
  }
}
