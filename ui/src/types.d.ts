// What Python sends and accepts. Keep in step with panel/api.py.
// The files here are plain scripts, not modules: a window opened from a file can't load modules.

type Lang = "fa" | "en";
type Engine = "local" | "online";
type Failure = "missing" | "no_sound" | "broken" | "rejected" | "internal";
type Reason = "seam" | "unsure" | "repeat" | "unwritten" | "damaged";
type Trouble = "offline" | "bad_key" | "no_key" | "no_credit" | "busy" | "cap" | "disk" | "folder" | "no_model" | "crash";

interface Recording {
  id: number;
  name: string;
  seconds: number;
  engine: Engine;
  state: "waiting" | "preparing" | "writing" | "done" | "failed" | "unknown";
  progress: number;
  error: Failure | null;
  marks: number;
}

interface PanelState {
  version: string;
  demo: boolean;
  language: Lang;
  files: Recording[];
  running: boolean;
  stopping: boolean;
  hold: { kind: Trouble; engine: Engine } | null;
  recent: string;
  battery: boolean;
  local: { ready: boolean; speed: number | null; measuring: boolean; download: number | null; download_failed: boolean; model: string; models: { name: string; megabytes: number; here: boolean }[] };
  online: { ready: boolean; speed: number; price: number; cap: number; spent: number };
  folder: string;
  home: string;
}

interface Run { text: string; at: number | null; reason: Reason | null }
interface Transcript {
  id: number;
  name: string;
  seconds: number;
  paragraphs: { of: number | null; start: number; runs: Run[] }[]; // `of`: the paragraph she can edit. She may have split it.
  edited: boolean;
  behind: boolean; // her changes are saved, but the text file could not be written
  sound: string | null;
  text_exists: boolean;
}
interface Kept { text: Transcript; other: string | null }
interface Exported { name?: string; error?: "no_browser" | "not_written" }
type FileKind = "docx" | "pdf";
interface Added { added: number; known: number; skipped: { name: string; why: Failure }[] }

interface PanelApi {
  state(): Promise<PanelState>;
  set_language(language: Lang): Promise<void>;
  choose_files(): Promise<Added | null>;
  remove(id: number): Promise<void>;
  retry(id: number): Promise<void>;
  clear_finished(): Promise<void>;
  start(engine: Engine): Promise<void>;
  resume(): Promise<void>;
  pause(): Promise<void>;
  settle(id: number, engine: Engine): Promise<void>;
  transcript(id: number): Promise<Transcript | null>;
  edit(id: number, of: number, text: string): Promise<Kept>;
  heard(id: number, at: number, done: boolean): Promise<Kept>; // a doubtful place she dealt with, or that taken back
  typing(on: boolean): Promise<void>;
  restore(id: number): Promise<Kept>;
  export(id: number, kind: FileKind): Promise<Exported>;
  playable(id: number): Promise<string | null>;
  open_text(id: number): Promise<boolean>;
  show_text(id: number): Promise<boolean>;
  open_folder(): Promise<boolean>;
  choose_folder(): Promise<boolean>;
  choose_model(name: string): Promise<boolean>;
  set_cap(dollars: number): Promise<void>;
  save_key(key: string): Promise<boolean>;
  forget_key(): Promise<void>;
  get_model(): Promise<void>;
  stop_model(): Promise<void>;
  measure(): Promise<void>;
}

interface Window {
  pywebview?: { api: PanelApi };
  adding(): void;
  added(answer: Added | null): void;
}
