import { Component, inject, signal } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';

import { apiError, Label, Project, RegisterApi, stringField } from './api';

@Component({
  selector: 'app-projects-page',
  templateUrl: './projects-page.html',
})
export class ProjectsPage {
  private readonly api = inject(RegisterApi);

  protected readonly projects = rxResource({ stream: () => this.api.get<Project[]>('/projects') });
  protected readonly labels = rxResource({ stream: () => this.api.get<Label[]>('/labels') });
  protected readonly saving = signal(false);
  protected readonly error = signal('');
  protected readonly apiError = apiError;

  protected async saveProject(event: SubmitEvent, project?: Project): Promise<void> {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    const values = new FormData(form);
    const body = {
      name: stringField(values, 'name'),
      description: stringField(values, 'description') || null,
    };
    await this.perform(async () => {
      if (project) {
        this.replaceProject(
          await this.api.write<Project>('PATCH', '/projects/' + project.id, body),
        );
      } else {
        this.replaceProject(await this.api.write<Project>('POST', '/projects', body));
        form.reset();
      }
    });
  }

  protected async toggleArchive(project: Project): Promise<void> {
    await this.perform(async () => {
      this.replaceProject(
        await this.api.write<Project>('PATCH', '/projects/' + project.id, {
          name: project.name,
          archived: !project.archived_at,
        }),
      );
    });
  }

  protected async saveLabel(event: SubmitEvent, label?: Label): Promise<void> {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    const name = stringField(new FormData(form), 'name');
    await this.perform(async () => {
      const updated = await this.api.write<Label>(
        label ? 'PATCH' : 'POST',
        label ? '/labels/' + label.id : '/labels',
        { name },
      );
      this.labels.update((items) =>
        [...(items ?? []).filter(({ id }) => id !== updated.id), updated].sort((a, b) =>
          a.name.localeCompare(b.name, 'it'),
        ),
      );
      if (!label) form.reset();
    });
  }

  protected async deleteLabel(label: Label): Promise<void> {
    if (!window.confirm('Rimuovere questa etichetta?')) return;
    await this.perform(async () => {
      await this.api.write<void>('DELETE', '/labels/' + label.id);
      this.labels.update((items) => (items ?? []).filter(({ id }) => id !== label.id));
    });
  }

  private replaceProject(project: Project): void {
    this.projects.update((items) =>
      [...(items ?? []).filter(({ id }) => id !== project.id), project].sort(
        (a, b) =>
          Number(!!a.archived_at) - Number(!!b.archived_at) || a.name.localeCompare(b.name, 'it'),
      ),
    );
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
