/** A text in every language the app is translated to. */
export interface LocalizedText {
  pl: string;
  en: string;
}

/** A numbered release: what a user-facing PR adds to `releases.json`. */
export interface Release {
  /** `MAJOR.MINOR.PATCH`; the newest release's number is the app version. */
  version: string;
  /** Day the release shipped, `YYYY-MM-DD`. */
  date: string;
  title: LocalizedText;
  /** Up to three changes the update banner shows. */
  highlights: LocalizedText[];
  /** Every change in the release, highlights included. */
  changes: LocalizedText[];
}

/** A change from before releases were numbered. */
export interface ArchiveEntry {
  /** Day the change shipped (the last day for a range), `YYYY-MM-DD`. */
  date: string;
  text: LocalizedText;
}

export interface ReleaseCatalog {
  /** Newest first. */
  releases: Release[];
  /** Newest first. */
  archive: ArchiveEntry[];
}
