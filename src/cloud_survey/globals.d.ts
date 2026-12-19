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
}
declare const data: {cloud: boolean; account?: string};
declare const modal: HTMLDialogElement;
declare function eventById(id: string): CloudEvent | undefined;
declare function details(event: CloudEvent): void;
declare function icon(name: string, size?: number): string;
declare function toast(message: string): void;
declare function esc(value: unknown): string;
declare function cloudRequest(name: string, payload: object): Promise<unknown>;
