// The sections of the Settings page, in the order they appear on the page.
// The profile menu links to some of them.
export const SETTINGS_SECTIONS = [
  "account",
  "security",
  "privacy",
  "preferences",
  "about",
  "help",
  "legal",
] as const;

export type SettingsSection = (typeof SETTINGS_SECTIONS)[number];
