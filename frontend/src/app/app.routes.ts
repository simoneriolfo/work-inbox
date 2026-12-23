import { Routes } from '@angular/router';

import { DashboardPage } from './register/dashboard-page';
import { ProjectsPage } from './register/projects-page';
import { TaskDetailPage } from './register/task-detail-page';
import { TaskListPage } from './register/task-list-page';
import { SectionPage } from './section-page';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
  { path: 'dashboard', title: 'Dashboard | Work Inbox', component: DashboardPage },
  {
    path: 'inbox',
    title: 'Inbox | Work Inbox',
    component: SectionPage,
    data: {
      title: 'Inbox',
      emptyTitle: 'La tua inbox è vuota',
      description: 'Qui troverai le richieste da rivedere.',
    },
  },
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
  {
    path: 'impostazioni',
    title: 'Impostazioni | Work Inbox',
    component: SectionPage,
    data: {
      title: 'Impostazioni',
      emptyTitle: 'Sorgenti disattivate',
      description: 'Email, GitHub e Teams sono disattivati. L’app è in modalità simulata.',
    },
  },
  { path: '**', redirectTo: 'dashboard' },
];
