// Fails when the application facts in src/appInfo.ts, or the version in
// package.json, differ from the project metadata they are taken from: the
// VERSION file and the Git remote.
// Run from frontend/: npm run check:app-info

import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const projectRoot = join(here, "..", "..");

const source = readFileSync(join(here, "..", "src", "appInfo.ts"), "utf8");
const constant = (name) => source.match(new RegExp(`export const ${name} =\\s*"([^"]*)"`))?.[1];

const problems = [];

const version = readFileSync(join(projectRoot, "VERSION"), "utf8").trim();
if (constant("APP_VERSION") !== version) {
  problems.push(`APP_VERSION is "${constant("APP_VERSION")}", VERSION is "${version}"`);
}

const packageVersion = JSON.parse(readFileSync(join(here, "..", "package.json"), "utf8")).version;
if (packageVersion !== version) {
  problems.push(`package.json version is "${packageVersion}", VERSION is "${version}"`);
}

try {
  const remote = execFileSync("git", ["remote", "get-url", "origin"], {
    cwd: projectRoot,
    encoding: "utf8",
  }).trim();
  const expected = remote
    .replace(/^git@github\.com:/, "https://github.com/")
    .replace(/\.git$/, "")
    .replace(/\/+$/, "");
  if (constant("REPOSITORY_URL") !== expected) {
    problems.push(`REPOSITORY_URL is "${constant("REPOSITORY_URL")}", the Git remote is "${expected}"`);
  }
} catch {
  // No Git remote to compare with (for example in a source archive).
}

if (problems.length) {
  console.error("src/appInfo.ts and package.json do not match the project metadata:");
  for (const problem of problems) console.error(`  - ${problem}`);
  process.exit(1);
}

console.log("src/appInfo.ts and package.json match VERSION and the Git remote.");
