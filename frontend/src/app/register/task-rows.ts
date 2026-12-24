import { Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { statuses, Task } from './api';
import { displayDate } from './dates';

@Component({
  selector: 'app-task-rows',
  imports: [RouterLink],
  template: `
    <ul class="task-rows">
      @for (task of tasks(); track task.id) {
        <li class="task-row">
          <div class="task-identity">
            <a [routerLink]="['/attivita', task.id]">{{ task.title }}</a>
            <p class="muted">
              {{ task.project?.name ?? 'Da classificare' }}
              @for (label of task.labels; track label.id) {
                <span class="tag">{{ label.name }}</span>
              }
            </p>
            @if (waiting() && task.waiting_for) {
              <p class="muted">In attesa di {{ task.waiting_for }}</p>
            }
            @if (waiting() && task.blocked_reason) {
              <p class="waiting-reason">{{ task.blocked_reason }}</p>
            }
          </div>
          <div class="task-meta">
            <span class="badge" [attr.data-status]="task.status">{{ statuses[task.status] }}</span>
            <span class="badge" [attr.data-priority]="task.priority">{{ task.priority }}</span>
            @if (waiting() ? task.follow_up_at : task.due_at; as date) {
              <span class="muted time">
                {{ waiting() ? 'Ricontatto' : 'Scadenza' }} · {{ displayDate(date, zone()) }}
              </span>
            }
          </div>
        </li>
      }
    </ul>
  `,
})
export class TaskRows {
  readonly tasks = input.required<Task[]>();
  readonly zone = input.required<string>();
  readonly waiting = input(false);
  protected readonly statuses = statuses;
  protected readonly displayDate = displayDate;
}
