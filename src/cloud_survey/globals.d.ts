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
declare const data: {cloud: boolean; account?: string; pcLinks?: PcState};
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
