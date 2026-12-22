// Contract with the private web shell patched by cloud_survey/apply.py.
interface CloudEvent {
  id: string;
  title: string;
  host?: string;
  platform?: string;
  method?: string;
  steps?: string;
  details?: string;
  description?: string;
  directUrl?: string;
  url?: string;
  relatedLinks?: (string | string[])[];
  entryUrl?: string;
  entryUrls?: string[];
  channelPage?: string | string[];
  conditions?: {key: string; kind: string}[];
  saved?: boolean;
  closed?: boolean;
  state?: string;
  source?: string;
  end?: string;
  until?: string;
  directKind?: string;
  days?: number | null;
  winners?: number;
  announcement?: string;
  result?: string;
}
interface PcJob {
  id: string;
  jobId?: string;
  state?: string;
  provider?: string;
  hops?: number;
}
interface PcState {
  connected?: boolean;
  cloud?: boolean;
  lastSeen?: string;
  jobs?: PcJob[];
}
declare const data: {cloud: boolean; account?: string; pcLinks?: PcState; today: string; events: CloudEvent[]};
declare const ui: {view: string; query: unknown};
interface CloudSummary {won: number; lost: number; pending: number; decided: number; total: number; rate: number | null}
declare const WinInsights: {
  records(events: CloudEvent[], today: string, days: number): CloudEvent[];
  summary(rows: CloudEvent[]): CloudSummary; percent(value: number | null): string;
};
declare function predictDraw(event: CloudEvent): {probability: number | null; kind?: string} | null;
declare function go(view: string): void;
declare function dialog(title: string, body: string, className?: string): void;
declare function mark(id: string, fields: object): Promise<void>;
declare const modal: HTMLDialogElement;
declare function eventById(id: string): CloudEvent | undefined;
declare function details(event: CloudEvent): void;
declare function icon(name: string, size?: number): string;
declare function toast(message: string): void;
declare function esc(value: unknown): string;
declare function cloudRequest(name: string, payload: object): Promise<unknown>;
declare function localDate(): string;
declare function entryPanel(event: CloudEvent): string;
declare function render(): void;
