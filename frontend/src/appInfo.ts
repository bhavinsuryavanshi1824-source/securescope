// Facts about the application shown on the Settings page. They are kept in
// one place so that every section shows the same values.
//
// APP_VERSION mirrors the VERSION file at the repository root and
// REPOSITORY_URL mirrors the Git remote. Run `npm run check:app-info` after
// changing either one; the script fails when they differ.

export const APP_NAME = "SecureScope AI";
export const APP_VERSION = "1.6.0";
export const APP_DESCRIPTION =
  "AI-assisted network vulnerability assessment and security reporting.";
// The disclaimer in the project README.
export const APP_INTENDED_USE =
  "This project is intended for educational and authorized security assessment purposes only.";
// The public source repository, from the project's Git remote.
export const REPOSITORY_URL = "https://github.com/bhavinsuryavanshi1824-source/securescope";
