import { HttpParams } from '@angular/common/http';
import { Component, computed, inject, input, signal } from '@angular/core';
import { rxResource, toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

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
  TaskDetail,
  TaskResults,
  TaskStatus,
} from './api';
import { TaskRows } from './task-rows';

const PAGE_SIZE = 30;
const filterKeys = [
  'q',
  'status',
  'source',
  'priority',
  'project_id',
  'label_id',
  'due_from',
  'due_to',
  'planned_day',
  'sort',
];

@Component({
  selector: 'app-task-list-page',
  imports: [RouterLink, TaskRows],
  templateUrl: './task-list-page.html',
})
export class TaskListPage {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  protected readonly api = inject(RegisterApi);

  readonly waiting = input.required<boolean>();

  protected readonly query = toSignal(this.route.queryParamMap, { requireSync: true });
  protected readonly page = computed(() => {
    const page = Number(this.query().get('pagina'));
    return Number.isInteger(page) && page > 0 && page <= 33334 ? page : 1;
  });
  protected readonly mode = computed(() => this.query().get('nuova'));
  protected readonly zone = computed(() =>
    this.api.settings.hasValue() ? this.api.settings.value().timezone : 'Europe/Rome',
  );
  protected readonly tasks = rxResource({
    params: () => ({ query: this.query(), waiting: this.waiting(), page: this.page() }),
    stream: ({ params }) => {
      let query = new HttpParams()
        .set('limit', PAGE_SIZE)
        .set('offset', (params.page - 1) * PAGE_SIZE);
      for (const key of filterKeys) {
        const value = params.query.get(key);
        if (value) query = query.set(key, value);
      }
      if (params.waiting) {
        query = query.set('status', 'waiting').set('sort', query.get('sort') ?? 'follow_up');
      }
      return this.api.get<TaskResults>('/tasks', query);
    },
  });
  protected readonly projects = rxResource({ stream: () => this.api.get<Project[]>('/projects') });
  protected readonly labels = rxResource({ stream: () => this.api.get<Label[]>('/labels') });
  protected readonly saving = signal(false);
  protected readonly error = signal('');
  protected readonly apiError = apiError;
  protected readonly statuses = statuses;
  protected readonly priorities = priorities;
  protected readonly statusKeys = Object.keys(statuses) as TaskStatus[];
  protected readonly priorityKeys = Object.keys(priorities) as Priority[];
  protected readonly pageSize = PAGE_SIZE;

  protected filter(event: SubmitEvent): void {
    event.preventDefault();
    const form = new FormData(event.currentTarget as HTMLFormElement);
    const queryParams = Object.fromEntries(
      filterKeys.map((key) => [key, stringField(form, key) || null]),
    );
    void this.router.navigate([], { relativeTo: this.route, queryParams });
  }

  protected async create(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    if (this.saving()) return;

    const form = new FormData(event.currentTarget as HTMLFormElement);
    const body = {
      title: stringField(form, 'title'),
      priority: stringField(form, 'priority'),
      project_id: numberField(form, 'project_id'),
    };
    this.error.set('');
    this.saving.set(true);
    try {
      const task =
        this.mode() === 'nota'
          ? await this.api.write<TaskDetail>('POST', '/notes', {
              ...body,
              note: stringField(form, 'note'),
            })
          : await this.api.write<TaskDetail>('POST', '/tasks', body);
      await this.router.navigate(['/attivita', task.id]);
    } catch (error) {
      this.error.set(apiError(error));
    } finally {
      this.saving.set(false);
    }
  }
}
