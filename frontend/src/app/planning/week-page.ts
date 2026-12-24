import { HttpParams } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { apiError, Project, RegisterApi, statuses, TaskDetail, TaskStatus } from '../register/api';
import { displayDate } from '../register/dates';

interface Counts {
  new: number;
  completed: number;
  blocked: number;
  open: number;
}

interface Block {
  task_id: number;
  title: string;
  version: number;
  day: string;
  minutes: number;
}

interface Workload {
  estimated_minutes: number;
  missing_estimates: number;
  actual_minutes: number;
  missing_actual: number;
}

interface Week {
  timezone: string;
  week_start: string;
  totals: Counts;
  projects: (Counts & { id: number | null; name: string })[];
  workload: Workload;
  days: (Workload & {
    day: string;
    tasks: {
      id: number;
      title: string;
      status: TaskStatus;
      estimated_minutes: number | null;
      actual_minutes: number | null;
      visible: boolean;
    }[];
  })[];
  history: {
    task_id: number;
    title: string;
    timestamp: string;
    summary: string;
    visible: boolean;
  }[];
  history_total: number;
  priority: { task_id: number; title: string; reasons: string[]; due_at: string | null }[];
  blocks: Block[];
  sources: {
    source: string;
    state: string;
    last_success: string | null;
    older_than_window: boolean;
  }[];
}

@Component({
  selector: 'app-week-page',
  imports: [RouterLink],
  templateUrl: './week-page.html',
  styleUrl: './week-page.css',
})
export class WeekPage {
  private readonly api = inject(RegisterApi);

  protected readonly filters = signal({ day: '', capacity: '480', project: '' });
  protected readonly report = rxResource({
    params: () => this.filters(),
    stream: ({ params }) => {
      let query = new HttpParams().set('capacity', params.capacity);
      if (params.day) query = query.set('day', params.day);
      if (params.project) query = query.set('project_id', params.project);
      return this.api.get<Week>('/reports/weekly', query);
    },
  });
  protected readonly projects = rxResource({
    stream: () => this.api.get<Project[]>('/projects'),
  });
  protected readonly saving = signal(false);
  protected readonly error = signal('');
  protected readonly notice = signal('');
  protected readonly statuses = statuses;
  protected readonly apiError = apiError;
  protected readonly sourceLabels: Record<string, string> = {
    email: 'Email aziendale',
    github: 'GitHub reale',
    teams: 'Teams reale',
  };
  protected readonly sourceStates: Record<string, string> = {
    never: 'Mai sincronizzata',
    stale: 'Ultimo successo oltre 24 ore fa',
    recent: 'Sincronizzata nelle ultime 24 ore',
    error: 'Ultima sincronizzazione non riuscita',
    running: 'Importazione in corso',
    unavailable: 'Collegamento non disponibile',
  };
  protected readonly reasons: Record<string, string> = {
    overdue: 'Scadenza superata',
    due_today: 'In scadenza oggi',
    P0: 'Priorità urgente P0 registrata',
    P1: 'Priorità alta P1 registrata',
  };

  protected showDate(value: string, zone: string): string {
    return displayDate({ kind: value.length === 10 ? 'date' : 'datetime', value }, zone);
  }

  protected weekday(value: string): string {
    return new Intl.DateTimeFormat('it-IT', {
      weekday: 'long',
      day: 'numeric',
      month: 'short',
      timeZone: 'UTC',
    }).format(new Date(value + 'T00:00:00Z'));
  }

  protected move(weekStart: string, days: number): void {
    const date = new Date(weekStart + 'T00:00:00Z');
    date.setUTCDate(date.getUTCDate() + days);
    this.filters.update((filters) => ({
      ...filters,
      day: days ? date.toISOString().slice(0, 10) : '',
    }));
    this.notice.set('');
  }

  protected apply(event: SubmitEvent): void {
    event.preventDefault();
    const form = new FormData(event.currentTarget as HTMLFormElement);
    this.filters.set({
      day: String(form.get('day') ?? ''),
      capacity: String(form.get('capacity') ?? 480),
      project: String(form.get('project') ?? ''),
    });
    this.notice.set('');
  }

  protected async confirm(block: Block): Promise<void> {
    if (this.saving()) return;
    this.saving.set(true);
    this.error.set('');
    this.notice.set('');
    try {
      await this.api.write<TaskDetail>('PATCH', '/tasks/' + block.task_id, {
        version: block.version,
        planned_at: { kind: 'date', value: block.day },
      });
      this.notice.set(`Pianificata «${block.title}».`);
    } catch (error) {
      this.error.set(apiError(error));
    } finally {
      this.report.reload();
      this.saving.set(false);
    }
  }
}
