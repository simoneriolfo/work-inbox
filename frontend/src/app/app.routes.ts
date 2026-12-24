import { Routes } from '@angular/router';

import { WeekPage } from './planning/week-page';
import { InboxPage } from './inbox/inbox-page';
import { DashboardPage } from './register/dashboard-page';
import { ProjectsPage } from './register/projects-page';
import { TaskDetailPage } from './register/task-detail-page';
import { TaskListPage } from './register/task-list-page';
import { ImapPage } from './imap/imap-page';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
  { path: 'dashboard', title: 'Dashboard | Work Inbox', component: DashboardPage },
  { path: 'settimana', title: 'Settimana | Work Inbox', component: WeekPage },
  { path: 'inbox', title: 'Inbox | Work Inbox', component: InboxPage },
  {
    path: 'attivita/in-attesa',
    title: 'In attesa | Work Inbox',
    component: TaskListPage,
    data: { waiting: true },
  },
  { path: 'attivita/:id', title: 'Dettaglio attività | Work Inbox', component: TaskDetailPage },
  {
    path: 'attivita',
    title: 'Attività | Work Inbox',
    component: TaskListPage,
    data: { waiting: false },
  },
  { path: 'progetti', title: 'Progetti | Work Inbox', component: ProjectsPage },
  { path: 'impostazioni', title: 'Impostazioni | Work Inbox', component: ImapPage },
  { path: '**', redirectTo: 'dashboard' },
];
