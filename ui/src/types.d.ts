// What Python sends and accepts. Keep in step with panel/api.py.
// The files here are plain scripts, not modules: a window opened from a file can't load modules.

type Lang = "fa" | "en";
type Engine = "local" | "online";
type Service = "elevenlabs" | "openrouter"; // whose key it is
type Failure = "missing" | "no_sound" | "broken" | "rejected" | "internal";
type Reason = "seam" | "unsure" | "repeat" | "unwritten" | "damaged";
type Trouble = "offline" | "bad_key" | "no_key" | "no_credit" | "busy" | "disk" | "folder" | "no_model" | "crash";

interface Recording {
  id: number;
  name: string;
  seconds: number;
  engine: Engine;
  state: "waiting" | "preparing" | "writing" | "done" | "failed" | "unknown";
  progress: number;
  error: Failure | null;
  marks: number;
  again: boolean; // she has a text already, and the one from the other place is not there yet
  held: boolean; // it waits, but the work going on now is only about another one
  lost: number; // dollars that an upload without an answer may have cost
}

interface PanelState {
  version: string;
  demo: boolean;
  language: Lang;
  files: Recording[];
  running: boolean;
  stopping: boolean;
  hold: { kind: Trouble; engine: Engine; file?: number } | null;
  recent: string;
  battery: boolean;
  local: { ready: boolean; speed: number | null; measuring: boolean; download: number | null; download_failed: boolean; model: string; title: string; models: { name: string; title: string; megabytes: number; here: boolean }[] };
  online: { ready: boolean; service: Service; speed: number; price: number; spent: number };
  place: Engine; // selected first when there is something to write
  follow: boolean; // while she listens, the text shows the word that is said
  folder: string;
  home: string;
  author: string;
  newest: boolean; // we looked, and there was nothing newer. False also means: not known, for example without internet.
  update: { version: string; megabytes: number; part: number | null; failed: boolean; here: boolean; installs: boolean } | null;
}

interface Run { text: string; at: number | null; reason: Reason | null; times: number[] } // `times`: when each word is said
interface Transcript {
  id: number;
  name: string;
  seconds: number;
  paragraphs: { of: number | null; start: number; runs: Run[] }[]; // `of`: the paragraph she can edit. She may have split it.
  edited: boolean;
  behind: boolean; // her changes are saved, but the text file could not be written
  sound: string | null;
  text_exists: boolean;
  loud: number[] | null; // how loud each part is, 0 to 1. Null for a text from before 0.6: ask with `loudness`.
  place: Engine; // where this text was written
  others: Engine[]; // where another text of this recording was written
}
interface Credit { left: number | null; used: number | null; problem: Trouble | "not_told" | null } // dollars
interface Kept { text: Transcript; other: string | null }
interface Exported { name?: string; error?: "no_browser" | "not_written" }
type FileKind = "docx" | "pdf" | "srt";
interface Hit { at: number; until: number; before: string; words: string; after: string } // when its first and its last word are said
interface Found { id: number; name: string; seconds: number; named: boolean; count: number; hits: Hit[] } // `named`: the name says it too. `hits`: the first ones
interface Answer { found: Found[] | null; busy: number; aside: number } // null: too little to look for. Not searched: `busy`, whose second text isn't finished, and the other text of `aside`
interface Added { added: number; known: number; skipped: { name: string; why: Failure }[] }

interface PanelApi {
  state(): Promise<PanelState>;
  set_language(language: Lang): Promise<void>;
  choose_files(): Promise<Added | null>;
  remove(id: number): Promise<void>;
  retry(id: number): Promise<void>;
  clear_finished(): Promise<void>;
  start(engine: Engine, only: number[] | null): Promise<void>; // `only`: the ones on the button, while others are held back
  resume(): Promise<void>;
  pause(): Promise<void>;
  settle(id: number, engine: Engine): Promise<void>;
  write_again(id: number, engine: Engine): Promise<boolean>; // the other text of a finished recording
  switch_text(id: number, place: Engine): Promise<Kept>;
  transcript(id: number): Promise<Transcript | null>;
  // `place`: the text she changed. Null: she has the other one in use by now, so nothing was changed.
  edit(id: number, of: number, text: string, place: Engine): Promise<Kept | null>;
  heard(id: number, at: number, done: boolean, place: Engine): Promise<Kept | null>; // a doubtful place she dealt with, or that taken back
  typing(on: boolean): Promise<void>;
  restore(id: number, place: Engine): Promise<Kept | null>;
  export(id: number, kind: FileKind): Promise<Exported>;
  search(query: string, id: number | null): Promise<Answer>; // with an id: every place in that recording
  playable(id: number): Promise<string | null>;
  loudness(id: number): Promise<number[] | null>; // measured now, once
  open_text(id: number): Promise<boolean>;
  show_text(id: number): Promise<boolean>;
  open_folder(): Promise<boolean>;
  choose_folder(): Promise<boolean>;
  choose_model(name: string): Promise<boolean>;
  set_place(place: Engine): Promise<void>;
  set_follow(on: boolean): Promise<void>;
  credit(): Promise<Credit>;
  save_key(key: string): Promise<boolean>;
  forget_key(): Promise<void>;
  get_model(): Promise<void>;
  stop_model(): Promise<void>;
  measure(): Promise<void>;
  open_link(what: "author" | "project" | "releases"): Promise<void>; // in her own browser
  update(): Promise<boolean>; // false: not in the middle of work
}

interface Window {
  pywebview?: { api: PanelApi };
  adding(): void;
  added(answer: Added | null): void;
}
