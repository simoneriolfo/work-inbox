import { HttpParams } from '@angular/common/http';
import { Component, computed, inject, signal } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { ActivatedRoute, RouterLink } from '@angular/router';

import {
  apiError,
  numberField,
  priorities,
  Priority,
  Project,
  RegisterApi,
  stringField,
  TaskChoice,
} from '../register/api';
import { DateField } from '../register/date-field';
import { displayDate } from '../register/dates';
import {
  actionNames,
  confidence,
  eventNames,
  InboxResults,
  Proposal,
  ProposalStatus,
  proposalStatuses,
  Revision,
  Simulation,
  SourceKind,
  sourceNames,
} from './models';

const PAGE_SIZE = 20;
type ReviewMode = 'accept' | 'link';

@Component({
  selector: 'app-inbox-page',
  imports: [DateField, RouterLink],
  templateUrl: './inbox-page.html',
  styleUrl: './inbox-page.css',
})
export class InboxPage {
  private readonly api = inject(RegisterApi);

  protected readonly filter = signal<ProposalStatus>('pending');
  protected readonly source = signal<SourceKind | ''>(
    inject(ActivatedRoute).snapshot.queryParamMap.get('source') === 'teams' ? 'teams' : '',
  );
  protected readonly page = signal(0);
  protected readonly review = signal<{ id: number; mode: ReviewMode } | null>(null);
  protected readonly busy = signal(false);
  protected readonly message = signal('');
  protected readonly error = signal('');
  protected readonly apiError = apiError;
  protected readonly filterOptions = Object.keys(proposalStatuses) as ProposalStatus[];
  protected readonly sourceOptions = Object.keys(sourceNames) as SourceKind[];
  protected readonly priorityOptions = Object.keys(priorities) as Priority[];
  protected readonly statuses = proposalStatuses;
  protected readonly sources = sourceNames;
  protected readonly actions = actionNames;
  protected readonly eventNames = eventNames;
  protected readonly confidence = confidence;
  protected readonly priorities = priorities;
  protected readonly displayDate = displayDate;
  protected readonly pageSize = PAGE_SIZE;
  protected readonly zone = computed(() =>
    this.api.settings.hasValue() ? this.api.settings.value().timezone : 'Europe/Rome',
  );

  protected readonly queue = rxResource({
    params: () => ({ status: this.filter(), source: this.source(), page: this.page() }),
    stream: ({ params }) => {
      let query = new HttpParams()
        .set('status', params.status)
        .set('offset', params.page * PAGE_SIZE);
      if (params.source) query = query.set('source', params.source);
      return this.api.get<InboxResults>('/inbox', query);
    },
  });
  protected readonly revisions = rxResource({
    stream: () => this.api.get<Revision[]>('/inbox/revisions'),
  });
  protected readonly provider = rxResource({
    stream: () => this.api.get<{ name: string; available: boolean }>('/inbox/provider'),
  });
  protected readonly projects = rxResource({
    params: () => this.review()?.mode === 'accept' || undefined,
    stream: () => this.api.get<Project[]>('/projects'),
  });
  protected readonly tasks = rxResource({
    params: () => this.review()?.mode === 'link' || undefined,
    stream: () => this.api.get<TaskChoice[]>('/tasks/choices'),
  });

  protected changeFilter(event: Event, field: 'status' | 'source'): void {
    const value = (event.target as HTMLSelectElement).value;
    if (field === 'status') this.filter.set(value as ProposalStatus);
    else this.source.set(value as SourceKind | '');
    this.page.set(0);
    this.review.set(null);
  }

  protected changePage(offset: number): void {
    this.page.update((page) => page + offset);
    this.review.set(null);
  }

  protected async simulate(preset: 'demo' | 'revision'): Promise<void> {
    await this.perform(async () => {
      const result = await this.api.write<Simulation>(
        'POST',
        '/inbox/simulate',
        { preset },
        65_000,
      );
      this.filter.set('pending');
      this.source.set('');
      this.page.set(0);
      const failures = result.invalid + result.unavailable;
      return (
        `${result.proposed} ${result.proposed === 1 ? 'nuova proposta' : 'nuove proposte'} · ${result.replay} ${result.replay === 1 ? 'acquisizione già presente' : 'acquisizioni già presenti'}` +
        (failures ? ` · ${failures} classificazioni da verificare` : '')
      );
    });
  }

  protected async retry(revision: Revision): Promise<void> {
    await this.perform(async () => {
      const result = await this.api.write<{ state: string; proposed: number }>(
        'POST',
        `/inbox/revisions/${revision.id}/retry`,
        {},
        20_000,
      );
      return result.state === 'classified'
        ? `Classificazione completata · ${result.proposed} ${result.proposed === 1 ? 'nuova proposta' : 'nuove proposte'}`
        : 'Classificazione da verificare. La fonte è ancora disponibile per la revisione.';
    });
  }

  protected startReview(row: Proposal, mode: ReviewMode): void {
    this.error.set('');
    this.review.set({ id: row.id, mode });
  }

  protected async accept(event: SubmitEvent, row: Proposal): Promise<void> {
    event.preventDefault();
    const form = new FormData(event.currentTarget as HTMLFormElement);
    const date = stringField(form, 'due_at');
    await this.perform(async () => {
      await this.api.write('POST', `/inbox/${row.id}/accept`, {
        title: stringField(form, 'title'),
        description: stringField(form, 'description') || null,
        project_id: numberField(form, 'project_id'),
        priority: stringField(form, 'priority'),
        due_at: date ? { kind: stringField(form, 'due_at_kind'), value: date } : null,
      });
      return 'Attività creata e fonte associata.';
    });
  }

  protected async link(event: SubmitEvent, row: Proposal): Promise<void> {
    event.preventDefault();
    const form = new FormData(event.currentTarget as HTMLFormElement);
    await this.perform(async () => {
      await this.api.write('POST', `/inbox/${row.id}/link`, {
        task_id: numberField(form, 'task_id'),
      });
      return 'Fonte associata all’attività scelta.';
    });
  }

  protected async decide(row: Proposal, action: 'ignore' | 'reopen'): Promise<void> {
    await this.perform(async () => {
      await this.api.write('POST', `/inbox/${row.id}/${action}`, {});
      return action === 'ignore' ? 'Proposta ignorata.' : 'Decisione annullata.';
    });
  }

  private async perform(action: () => Promise<string>): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.message.set('');
    try {
      this.message.set(await action());
      this.review.set(null);
      if (this.page() > 0 && this.queue.hasValue() && this.queue.value().items.length === 1) {
        this.page.update((page) => page - 1);
      }
      this.queue.reload();
      this.revisions.reload();
    } catch (error) {
      this.error.set(apiError(error));
    } finally {
      this.busy.set(false);
    }
  }
}
