import { HttpClient, HttpErrorResponse, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { firstValueFrom } from 'rxjs';

export type TaskStatus = 'todo' | 'in_progress' | 'waiting' | 'done' | 'cancelled';
export type Priority = 'P0' | 'P1' | 'P2' | 'P3';
export type Temporal = { kind: 'date' | 'datetime'; value: string };

export const statuses: Record<TaskStatus, string> = {
  todo: 'Da fare',
  in_progress: 'In corso',
  waiting: 'In attesa',
  done: 'Completata',
  cancelled: 'Annullata',
};

export const priorities: Record<Priority, string> = {
  P0: 'P0 · Urgente',
  P1: 'P1 · Alta',
  P2: 'P2 · Normale',
  P3: 'P3 · Bassa',
};

export interface Label {
  id: number;
  name: string;
}

export interface Project {
  id: number;
  name: string;
  description: string | null;
  archived_at: string | null;
}

export interface TaskChoice {
  id: number;
  title: string;
  status: TaskStatus;
}

export interface Task extends TaskChoice {
  version: number;
  priority: Priority;
  project: Project | null;
  labels: Label[];
  due_at: Temporal | null;
  planned_at: Temporal | null;
  follow_up_at: Temporal | null;
  blocked_reason: string | null;
  waiting_for: string | null;
  updated_at: string;
}

export interface TaskEvent {
  id: number;
  event_type: string;
  change_summary: string;
  note: string | null;
  timestamp: string;
}

export interface TaskDetail extends Task {
  description: string | null;
  requester: string | null;
  assignee: string | null;
  estimated_minutes: number | null;
  actual_minutes: number | null;
  created_at: string;
  completed_at: string | null;
  dependencies: TaskChoice[];
  events: TaskEvent[];
  transitions: TaskStatus[];
  sources: {
    kind: string;
    reference: string;
    native_url?: string | null;
    subject: string;
    revision: number;
    relation: string;
  }[];
}

export interface TaskResults {
  total: number;
  items: Task[];
}

export interface Dashboard {
  timezone: string;
  today: string;
  counts: Record<TaskStatus, number>;
  overdue: number;
  due_today: number;
  focus: Task[];
  waiting: Task[];
  follow_ups: Task[];
}

const errors: Record<string, string> = {
  teams_unavailable: 'Accesso Teams non disponibile per l’ambito selezionato.',
  teams_throttled: 'Quota Teams raggiunta. Il pannello indica quando riprovare.',
  teams_backoff: 'Attendi l’orario indicato prima di riprovare.',
  github_access_denied: 'Accesso GitHub negato o repository non disponibile.',
  github_rate_limit: 'Quota GitHub raggiunta. Il pannello indica quando riprovare.',
  github_backoff: 'Attendi l’orario indicato prima di riprovare.',
  github_busy: 'Sincronizzazione già in corso per questo repository.',
  github_closure_review: 'Valuta la chiusura dall’attività esistente.',

  imap_disabled: 'Attiva la simulazione prima di sincronizzare.',
  imap_backoff: 'Attendi l’orario indicato prima di riprovare.',
  imap_read_failed: 'La lettura IMAP è fallita. Il cursore è stato conservato.',
  invalid_request: 'Controlla i valori inseriti, inclusi campi obbligatori e intervalli di date.',
  task_not_found: 'Questa attività non è più disponibile.',
  data_conflict: 'Il nome è già in uso o la modifica è incompatibile con i dati salvati.',
  invalid_project: 'Il progetto scelto non è disponibile. Aggiorna la pagina e riprova.',
  invalid_label: 'Una delle etichette scelte non è più disponibile.',
  invalid_dependency: 'Una delle attività scelte come dipendenza non è più disponibile.',
  invalid_transition: 'Questo passaggio di stato non è disponibile.',
  invalid_local_time: 'Questo orario locale è inesistente o ambiguo. Scegli un altro orario.',
  waiting_reason_required: 'Indica il motivo dell’attesa.',
  version_conflict: 'L’attività è cambiata. Ricaricala prima di salvare di nuovo.',
  dependency_cycle: 'La modifica creerebbe una dipendenza circolare.',
  dependency_pending: 'Completa le attività da cui dipende prima di cambiare stato.',
  task_in_use: 'Altre attività dipendono da questa. Rimuovi prima i collegamenti.',
  label_in_use: 'L’etichetta è associata a una o più attività.',
  database_unavailable: 'Il database locale non è disponibile. Riprova tra poco.',
  proposal_not_found: 'La proposta non è più disponibile.',
  proposal_decided: 'La proposta è già stata risolta o è in elaborazione. Aggiorna la coda.',
  revision_not_found: 'La revisione non è più disponibile.',
  revision_cannot_retry: 'Questa revisione non può essere classificata di nuovo.',
  source_revision_conflict: 'La stessa revisione contiene dati diversi.',
};

export function apiError(error: unknown): string {
  if (error instanceof HttpErrorResponse && typeof error.error?.detail === 'string') {
    return errors[error.error.detail] ?? 'La richiesta al backend non è riuscita.';
  }
  return 'Il backend locale non risponde. Verifica che il servizio sia avviato.';
}

@Injectable({ providedIn: 'root' })
export class RegisterApi {
  private readonly http = inject(HttpClient);

  readonly settings = rxResource({
    stream: () => this.get<{ timezone: string }>('/config'),
  });

  get<T>(path: string, params = new HttpParams()) {
    return this.http.get<T>('/api' + path, { params, timeout: 8000 });
  }

  write<T>(method: 'POST' | 'PATCH' | 'DELETE', path: string, body?: object, timeout = 10000) {
    return firstValueFrom(
      this.http.request<T>(method, '/api' + path, {
        body,
        headers: { 'X-Work-Inbox': '1' },
        timeout,
      }),
    );
  }
}

export function stringField(form: FormData, key: string): string {
  return String(form.get(key) ?? '').trim();
}

export function numberField(form: FormData, key: string): number | null {
  const value = stringField(form, key);
  return value ? Number(value) : null;
}
