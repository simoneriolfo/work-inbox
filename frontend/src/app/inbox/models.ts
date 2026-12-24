import { Priority } from '../register/api';

export type ProposalStatus = 'pending' | 'accepted' | 'ignored' | 'linked' | 'superseded';
export type SourceKind = 'email' | 'github' | 'teams' | 'manual';

export const sourceNames: Record<SourceKind, string> = {
  email: 'Email',
  github: 'GitHub',
  teams: 'Teams sintetico',
  manual: 'Nota sintetica',
};

export const proposalStatuses: Record<ProposalStatus, string> = {
  pending: 'Da rivedere',
  accepted: 'Accettate',
  ignored: 'Ignorate',
  linked: 'Associate',
  superseded: 'Superate',
};

export const actionNames = {
  create_task: 'Nuova attività',
  update_task: 'Possibile aggiornamento',
  link_existing: 'Possibile associazione',
  request_clarification: 'Da chiarire',
};

export const eventNames: Record<string, string> = {
  captured: 'Fonte acquisita',
  classified: 'Fonte classificata',
  invalid: 'Risultato non valido',
  unavailable: 'Classificatore non disponibile',
  proposed: 'Proposta creata',
  accepted: 'Attività creata',
  linked: 'Fonte associata',
  ignored: 'Proposta ignorata',
  superseded: 'Proposta superata',
  reopened: 'Decisione annullata',
  retry: 'Classificazione richiesta di nuovo',
};

export interface Revision {
  id: number;
  revision: number;
  kind: SourceKind;
  reference: string;
  subject: string;
  excerpt: string;
  source_date: string;
  real_imap?: boolean;
  native_url?: string | null;
  state: 'processing' | 'classified' | 'invalid' | 'unavailable' | 'superseded';
  classification: 'action_required' | 'update' | 'informational' | 'uncertain' | null;
  provider: string;
  retryable: boolean;
}

export interface Proposal {
  id: number;
  status: ProposalStatus;
  source: Revision;
  proposal: {
    action_kind: keyof typeof actionNames;
    title: string;
    description: string | null;
    due_at: string | null;
    due_precision: 'date' | 'datetime' | null;
    priority_suggested: Priority | null;
    evidence: string;
    confidence: 'low' | 'medium' | 'high';
    ambiguities: string[];
  };
  linked_task_id: number | null;
  suggestions: {
    kind: 'task' | 'proposal';
    id: number;
    title: string;
    match: 'reference' | 'similar';
  }[];
  events: { event: string; actor: 'system' | 'local_user'; timestamp: string }[];
}

export interface InboxResults {
  items: Proposal[];
  total: number;
}

export interface Simulation {
  classified: number;
  invalid: number;
  unavailable: number;
  superseded: number;
  replay: number;
  proposed: number;
}

export const confidence = { low: 'Bassa', medium: 'Media', high: 'Alta' };
