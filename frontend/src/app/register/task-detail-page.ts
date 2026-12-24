import { Component, computed, inject, input, signal } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { Router, RouterLink } from '@angular/router';

import {
  apiError,
  Label,
  numberField,
  priorities,
  Priority,
  Project,
  RegisterApi,
  statuses,
  stringField,
  TaskChoice,
  TaskDetail,
  TaskStatus,
  Temporal,
} from './api';
import { DateField } from './date-field';
import { displayDate, localInput } from './dates';

const transitionLabels: Record<TaskStatus, string> = {
  todo: 'Riporta a Da fare',
  in_progress: 'Avvia',
  waiting: 'Metti in attesa',
  done: 'Completa',
  cancelled: 'Annulla attività',
};

@Component({
  selector: 'app-task-detail-page',
  imports: [DateField, RouterLink],
  templateUrl: './task-detail-page.html',
})
export class TaskDetailPage {
  private readonly api = inject(RegisterApi);
  private readonly router = inject(Router);
  readonly id = input.required<string>();

  protected readonly statuses = statuses;
  protected readonly priorities = priorities;
  protected readonly priorityKeys = Object.keys(priorities) as Priority[];
  protected readonly apiError = apiError;
  protected readonly displayDate = displayDate;
  protected readonly saving = signal(false);
  protected readonly error = signal('');
  protected readonly editing = signal(false);
  protected readonly holding = signal(false);
  protected readonly settings = this.api.settings;
  protected readonly zone = computed(() =>
    this.settings.hasValue() ? this.settings.value().timezone : 'Europe/Rome',
  );
  protected readonly record = rxResource({
    params: () => this.id(),
    stream: ({ params }) => this.api.get<TaskDetail>('/tasks/' + encodeURIComponent(params)),
  });
  protected readonly projects = rxResource({
    params: () => this.editing() || undefined,
    stream: () => this.api.get<Project[]>('/projects'),
  });
  protected readonly labels = rxResource({
    params: () => this.editing() || undefined,
    stream: () => this.api.get<Label[]>('/labels'),
  });
  protected readonly choices = rxResource({
    params: () => this.editing() || undefined,
    stream: () => this.api.get<TaskChoice[]>('/tasks/choices'),
  });
  protected readonly selectedLabels = computed(() =>
    this.record.hasValue()
      ? new Set(this.record.value().labels.map(({ id }) => id))
      : new Set<number>(),
  );
  protected readonly selectedDependencies = computed(() =>
    this.record.hasValue()
      ? new Set(this.record.value().dependencies.map(({ id }) => id))
      : new Set<number>(),
  );

  protected actionLabel(status: TaskStatus, next: TaskStatus): string {
    if (next === 'todo' && (status === 'done' || status === 'cancelled')) return 'Riapri';
    if (status === 'waiting' && next === 'in_progress') return 'Riprendi';
    return transitionLabels[next];
  }

  protected startEdit(): void {
    this.error.set('');
    this.holding.set(false);
    this.editing.set(true);
  }

  protected changeStatus(task: TaskDetail, status: TaskStatus): void {
    this.error.set('');
    if (status === 'waiting') {
      this.holding.set(true);
      return;
    }
    void this.transition(task, status);
  }

  protected async hold(event: SubmitEvent, task: TaskDetail): Promise<void> {
    event.preventDefault();
    const form = new FormData(event.currentTarget as HTMLFormElement);
    await this.transition(task, 'waiting', stringField(form, 'blocked_reason'));
  }

  private async transition(task: TaskDetail, status: TaskStatus, reason?: string): Promise<void> {
    await this.perform(async () => {
      const updated = await this.api.write<TaskDetail>('POST', `/tasks/${task.id}/transition`, {
        version: task.version,
        status,
        blocked_reason: reason,
      });
      this.record.set(updated);
      this.holding.set(false);
    });
  }

  protected async save(event: SubmitEvent, task: TaskDetail): Promise<void> {
    event.preventDefault();
    const form = new FormData(event.currentTarget as HTMLFormElement);
    const dateField = (name: string, previous: Temporal | null): Temporal | null => {
      const value = stringField(form, name);
      if (!value) return null;
      const kind = stringField(form, name + '_kind') === 'datetime' ? 'datetime' : 'date';
      return previous?.kind === kind && value === localInput(previous, this.zone())
        ? previous
        : { kind, value };
    };

    await this.perform(async () => {
      const updated = await this.api.write<TaskDetail>('PATCH', '/tasks/' + task.id, {
        version: task.version,
        title: stringField(form, 'title'),
        description: stringField(form, 'description') || null,
        project_id: numberField(form, 'project_id'),
        priority: stringField(form, 'priority'),
        requester: stringField(form, 'requester') || null,
        assignee: stringField(form, 'assignee') || null,
        waiting_for: stringField(form, 'waiting_for') || null,
        blocked_reason: stringField(form, 'blocked_reason') || null,
        estimated_minutes: numberField(form, 'estimated_minutes'),
        actual_minutes: numberField(form, 'actual_minutes'),
        due_at: dateField('due_at', task.due_at),
        planned_at: dateField('planned_at', task.planned_at),
        follow_up_at: dateField('follow_up_at', task.follow_up_at),
        label_ids: form.getAll('label_id').map(Number),
        dependency_ids: form.getAll('dependency_id').map(Number),
      });
      this.record.set(updated);
      this.editing.set(false);
    });
  }

  protected async addNote(event: SubmitEvent, task: TaskDetail): Promise<void> {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    await this.perform(async () => {
      const updated = await this.api.write<TaskDetail>('POST', `/tasks/${task.id}/notes`, {
        version: task.version,
        note: stringField(new FormData(form), 'note'),
      });
      this.record.set(updated);
      form.reset();
    });
  }

  protected async remove(task: TaskDetail): Promise<void> {
    if (!window.confirm('Rimuovere questa attività dal registro?')) return;
    await this.perform(async () => {
      await this.api.write<void>('DELETE', `/tasks/${task.id}?version=${task.version}`);
      await this.router.navigate(['/attivita']);
    });
  }

  protected reload(): void {
    this.error.set('');
    this.editing.set(false);
    this.holding.set(false);
    this.record.reload();
  }

  private async perform(action: () => Promise<void>): Promise<void> {
    if (this.saving()) return;
    this.error.set('');
    this.saving.set(true);
    try {
      await action();
    } catch (error) {
      this.error.set(apiError(error));
    } finally {
      this.saving.set(false);
    }
  }
}
