import { Component, computed, input, linkedSignal } from '@angular/core';

import { Temporal } from './api';
import { localInput } from './dates';

@Component({
  selector: 'app-date-field',
  template: `
    <fieldset class="date-field">
      <legend>{{ label() }}</legend>
      <label
        >Precisione
        <select [name]="name() + '_kind'" (change)="changeKind($event)">
          <option value="date" [selected]="kind() === 'date'">Giorno</option>
          <option value="datetime" [selected]="kind() === 'datetime'">Data e ora</option>
        </select>
      </label>
      <label
        >{{ kind() === 'date' ? 'Data' : 'Data e ora' }}
        <input
          [name]="name()"
          [type]="kind() === 'date' ? 'date' : 'datetime-local'"
          [value]="value()"
        />
      </label>
    </fieldset>
  `,
})
export class DateField {
  readonly label = input.required<string>();
  readonly name = input.required<string>();
  readonly temporal = input.required<Temporal | null>();
  readonly zone = input.required<string>();

  protected readonly kind = linkedSignal(() => this.temporal()?.kind ?? 'date');
  protected readonly value = computed(() => {
    const temporal = this.temporal();
    return temporal?.kind === this.kind() ? localInput(temporal, this.zone()) : '';
  });

  protected changeKind(event: Event): void {
    this.kind.set((event.target as HTMLSelectElement).value === 'datetime' ? 'datetime' : 'date');
  }
}
