import type { SavedStatus } from "./api";

/** The application tracker's stages, in order. */
export const STATUSES: SavedStatus[] = ["saved", "applied", "interviewing", "offer", "rejected"];

export const STATUS_LABEL: Record<SavedStatus, string> = {
  saved: "Saved",
  applied: "Applied",
  interviewing: "Interviewing",
  offer: "Offer",
  rejected: "Not this time",
};
