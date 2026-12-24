import { Component, computed, inject, signal } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { apiError, Dashboard, RegisterApi, statuses, TaskStatus } from './api';
import { displayDate } from './dates';
import { TaskRows } from './task-rows';

type SourceState = 'disabled' | 'never' | 'current' | 'stale' | 'error';

interface Today extends Dashboard {
  real_imap?: { state: string; last_success: string | null } | null;
  pending: number;
  new_items: number;
  imap: { state: SourceState; last_success: string | null };
}

interface Briefing {
  current: Today;
  drafts: { slot: string; created_at: string; snapshot: Today }[];
}

@Component({
  selector: 'app-dashboard-page',
  imports: [RouterLink, TaskRows],
  templateUrl: './dashboard-page.html',
})
export class DashboardPage {
  private readonly api = inject(RegisterApi);

  protected readonly dashboard = rxResource({
    stream: () => this.api.get<Briefing>('/briefings/today'),
  });
  protected readonly selection = signal('live');
  protected readonly selected = computed(() => {
    const data = this.dashboard.value();
    return data?.drafts.find((draft) => draft.slot === this.selection());
  });
  protected readonly routineWaiting = computed(() => {
    if (!this.dashboard.hasValue()) return [];
    const live = this.dashboard.value().current;
    const due = new Set(live.follow_ups.map(({ id }) => id));
    return (this.selected()?.snapshot ?? live).waiting.filter(({ id }) => !due.has(id));
  });
  protected readonly imapStates: Record<SourceState, string> = {
    disabled: 'Disattivata',
    never: 'Mai sincronizzata',
    current: 'Aggiornata',
    stale: 'Aggiornamento oltre 24 ore fa',
    error: 'Ultima sincronizzazione non riuscita',
  };
  protected readonly statuses = statuses;
  protected readonly statusKeys = Object.keys(statuses) as TaskStatus[];
  protected readonly apiError = apiError;
  protected readonly displayDate = displayDate;
}
