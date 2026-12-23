import { Component, inject } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { apiError, Dashboard, RegisterApi, statuses, TaskStatus } from './api';
import { displayDate } from './dates';
import { TaskRows } from './task-rows';

@Component({
  selector: 'app-dashboard-page',
  imports: [RouterLink, TaskRows],
  templateUrl: './dashboard-page.html',
})
export class DashboardPage {
  private readonly api = inject(RegisterApi);

  protected readonly dashboard = rxResource({
    stream: () => this.api.get<Dashboard>('/dashboard'),
  });
  protected readonly statuses = statuses;
  protected readonly statusKeys = Object.keys(statuses) as TaskStatus[];
  protected readonly apiError = apiError;
  protected readonly displayDate = displayDate;
}
