import { HttpClient } from '@angular/common/http';
import { Component, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { catchError, map, of } from 'rxjs';

import { sections } from './sections';

@Component({
  selector: 'app-root',
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App {
  protected readonly sections = sections;
  protected readonly health = toSignal(
    inject(HttpClient)
      .get<{ status: 'ok' }>('/health', { timeout: 5000 })
      .pipe(
        map((response) => (response.status === 'ok' ? 'ready' : 'unavailable')),
        catchError(() => of('unavailable')),
      ),
    { initialValue: 'checking' },
  );
}
