import { useEffect, useState, type ReactNode } from "react";

import {
  Bot,
  CircleHelp,
  ExternalLink,
  Eye,
  Info,
  KeyRound,
  Laptop,
  Lock,
  LogOut,
  Scale,
  Settings,
  SlidersHorizontal,
  UserRound,
  type LucideIcon,
} from "lucide-react";

import {
  APP_DESCRIPTION,
  APP_INTENDED_USE,
  APP_NAME,
  APP_VERSION,
  REPOSITORY_URL,
} from "../appInfo";
import { errorMessage } from "../api";
import { useAuth } from "../auth-context";
import { PageHeader } from "../components/Primitives";
import { GlassCard } from "../components/GlassCard";
import { LeonConsent, LeonDataUseNotice } from "../components/LeonConsent";
import { Reveal } from "../components/Reveal";
import { UserAvatar } from "../components/UserAvatar";
import {
  getLeonStatus,
  setLeonConsent,
  type LeonConsentPurpose,
  type LeonStatus,
} from "../leon";
import { SETTINGS_SECTIONS, type SettingsSection } from "../settings";
import { supabase, SUPABASE_SETUP_MESSAGE } from "../supabase";
import { displayDate } from "../theme";

const SECTION_META: Record<
  SettingsSection,
  { label: string; icon: LucideIcon; summary: string }
> = {
  account: {
    label: "Account",
    icon: UserRound,
    summary: "The account you are signed in with. Supabase Auth provides these details.",
  },
  security: {
    label: "Security",
    icon: Lock,
    summary: "Password and session controls for this account.",
  },
  privacy: {
    label: "Privacy",
    icon: Eye,
    summary: "How this application handles your account and scan data.",
  },
  preferences: {
    label: "Preferences",
    icon: SlidersHorizontal,
    summary: "Display, language and notification preferences.",
  },
  about: {
    label: "About",
    icon: Info,
    summary: "Application information.",
  },
  help: {
    label: "Help & Support",
    icon: CircleHelp,
    summary: "Documentation and ways to get help.",
  },
  legal: {
    label: "Legal",
    icon: Scale,
    summary: "Legal documents.",
  },
};

const SIGN_IN_METHODS: Record<string, string> = {
  email: "Email and password",
  google: "Google",
  apple: "Apple",
};

type Notice = { tone: "success" | "error"; text: string };
type Fact = { label: string; value: ReactNode; hint?: string };

const dateOr = (value?: string) => (value ? displayDate(value) : "Not available");

// A label and its value, with an optional note under the value.
function Facts({ rows }: { rows: Fact[] }) {
  return (
    <dl className="settings__facts">
      {rows.map((row) => (
        <div className="settings__fact" key={row.label}>
          <dt>{row.label}</dt>
          <dd>
            {row.value}
            {row.hint ? <span className="settings__fact-hint">{row.hint}</span> : null}
          </dd>
        </div>
      ))}
    </dl>
  );
}

// Marks something the application does not have, so that a reader does not
// mistake it for a working feature.
function NotAvailable({ label }: { label: string }) {
  return <span className="badge badge--neutral">{label}</span>;
}

function Sub({ icon: Icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <h3 className="settings__sub">
      <Icon aria-hidden="true" />
      {children}
    </h3>
  );
}

function NoticeLine({ notice }: { notice: Notice | null }) {
  if (!notice) return null;
  return (
    <p
      className={`alert alert--${notice.tone}`}
      role={notice.tone === "error" ? "alert" : "status"}
    >
      {notice.text}
    </p>
  );
}

function Section({ id, children }: { id: SettingsSection; children: ReactNode }) {
  const { label, icon: Icon, summary } = SECTION_META[id];
  return (
    <section
      id={`settings-${id}`}
      className="settings__section"
      aria-labelledby={`settings-${id}-title`}
    >
      <GlassCard className="card-pad">
        <div className="card-head">
          <div>
            <h2 className="card-title" id={`settings-${id}-title`} tabIndex={-1}>
              <Icon aria-hidden="true" />
              {label}
            </h2>
            <p className="card-sub">{summary}</p>
          </div>
        </div>
        {children}
      </GlassCard>
    </section>
  );
}

// A link that leaves the application. It opens in a new tab and cannot
// reach back into this one.
function OutLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children}
      <ExternalLink aria-hidden="true" />
    </a>
  );
}

// The Settings page: account details, security controls, a description of
// how data is handled, preferences, and information about the application.
//
// Only controls the application really has are offered. Everything else is
// labelled as not implemented, not available or not published.
export function SettingsPage({ section, jump }: { section: SettingsSection | null; jump: number }) {
  const { user, token, logout } = useAuth();
  const [active, setActive] = useState<SettingsSection>(section ?? "account");
  // Leon's status, for the data-sharing control under Privacy.
  const [leon, setLeon] = useState<LeonStatus | null>(null);
  const [leonState, setLeonState] = useState<"loading" | "ready" | "unavailable">("loading");
  const [consentBusy, setConsentBusy] = useState(false);
  const [consentNotice, setConsentNotice] = useState<Notice | null>(null);
  const [resetBusy, setResetBusy] = useState(false);
  const [resetNotice, setResetNotice] = useState<Notice | null>(null);
  const [othersBusy, setOthersBusy] = useState(false);
  const [othersNotice, setOthersNotice] = useState<Notice | null>(null);

  // The profile menu names a section: scroll to it and move focus to its
  // heading. Without a section the page opens at the top with focus on the
  // title.
  useEffect(() => {
    const heading = section
      ? document.querySelector<HTMLElement>(`#settings-${section} h2`)
      : document.getElementById("settings-title");
    if (section) document.getElementById(`settings-${section}`)?.scrollIntoView({ block: "start" });
    else window.scrollTo({ top: 0 });
    heading?.focus({ preventScroll: true });
  }, [section, jump]);

  // The navigation follows the section that is at the top of the viewport.
  // Opening the page scrolls to the top or to the section the profile menu
  // named, and the browser reports that as a scroll as well.
  useEffect(() => {
    const update = () => {
      let current: SettingsSection = SETTINGS_SECTIONS[0];
      if (window.scrollY > 0) {
        for (const id of SETTINGS_SECTIONS) {
          const element = document.getElementById(`settings-${id}`);
          if (element && element.getBoundingClientRect().top <= 140) current = id;
        }
      }
      setActive(current);
    };
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, []);

  // A server without Leon answers 404; the section then says that no AI
  // provider is involved.
  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const status = await getLeonStatus(token);
        if (!cancelled) {
          setLeon(status);
          setLeonState("ready");
        }
      } catch {
        if (!cancelled) setLeonState("unavailable");
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [token]);

  // One purpose at a time. The answer carries both flags, so the switches
  // show what the server holds: one choice never changes the other here.
  const changeConsent = async (purpose: LeonConsentPurpose, next: boolean) => {
    setConsentBusy(true);
    setConsentNotice(null);
    try {
      const result = await setLeonConsent(token, purpose, next);
      setLeon((current) => (current ? { ...current, consent: result } : current));
    } catch (error) {
      setConsentNotice({
        tone: "error",
        text: errorMessage(error, "The setting could not be saved. Please try again."),
      });
    } finally {
      setConsentBusy(false);
    }
  };

  const go = (id: SettingsSection) => {
    setActive(id);
    const target = document.getElementById(`settings-${id}`);
    target?.scrollIntoView({ block: "start" });
    target?.querySelector<HTMLElement>("h2")?.focus({ preventScroll: true });
  };

  const sendReset = async () => {
    if (!supabase) {
      setResetNotice({ tone: "error", text: SUPABASE_SETUP_MESSAGE });
      return;
    }
    if (!user?.email) {
      setResetNotice({ tone: "error", text: "This account has no email address." });
      return;
    }
    setResetBusy(true);
    setResetNotice(null);
    try {
      const { error } = await supabase.auth.resetPasswordForEmail(user.email, {
        redirectTo: `${window.location.origin}/reset-confirm`,
      });
      if (error) throw error;
      setResetNotice({
        tone: "success",
        text: `If this account has a password, a reset link has been sent to ${user.email}. The link opens the page where you choose a new password.`,
      });
    } catch (error) {
      setResetNotice({
        tone: "error",
        text: errorMessage(error, "Could not send the reset email. Please try again."),
      });
    } finally {
      setResetBusy(false);
    }
  };

  const signOutOthers = async () => {
    if (!supabase) {
      setOthersNotice({ tone: "error", text: SUPABASE_SETUP_MESSAGE });
      return;
    }
    setOthersBusy(true);
    setOthersNotice(null);
    try {
      // Revokes every session of this account except the current one.
      const { error } = await supabase.auth.signOut({ scope: "others" });
      if (error) throw error;
      setOthersNotice({
        tone: "success",
        text: "Every other device has been signed out. You are still signed in here.",
      });
    } catch (error) {
      setOthersNotice({
        tone: "error",
        text: errorMessage(error, "Could not sign out the other devices. Please try again."),
      });
    } finally {
      setOthersBusy(false);
    }
  };

  if (!user) {
    return (
      <div className="page">
        <PageHeader
          eyebrow="Workspace"
          icon={<Settings aria-hidden="true" />}
          title="Settings"
          subtitle="Your account, security and privacy controls, preferences, and information about SecureScope AI."
        />
        <p className="alert alert--error" role="alert">
          No signed-in account was found. Sign in again to view your settings.
        </p>
      </div>
    );
  }

  const signInMethod = user.provider
    ? (SIGN_IN_METHODS[user.provider] ?? user.provider)
    : "Not available";
  const externalSignIn = user.provider === "google" || user.provider === "apple";

  return (
    <div className="page">
      <PageHeader
        eyebrow="Workspace"
        icon={<Settings aria-hidden="true" />}
        title="Settings"
        subtitle="Your account, security and privacy controls, preferences, and information about SecureScope AI."
        titleId="settings-title"
        titleTabIndex={-1}
      />

      <div className="settings">
        <nav className="settings__nav" aria-label="Settings sections">
          {SETTINGS_SECTIONS.map((id) => {
            const Icon = SECTION_META[id].icon;
            return (
              <button
                key={id}
                type="button"
                className="settings__nav-item"
                aria-current={active === id ? "true" : undefined}
                onClick={() => go(id)}
              >
                <Icon aria-hidden="true" />
                {SECTION_META[id].label}
              </button>
            );
          })}
        </nav>

        <div className="settings__sections">
          <Reveal>
            <Section id="account">
              <div className="settings__profile">
                <UserAvatar key={user.avatarUrl} user={user} className="settings__avatar" />
                <p className="settings__text">
                  {user.avatarUrl
                    ? "Your profile picture comes from your sign-in provider."
                    : "Your initials are shown because this account has no profile picture."}
                </p>
              </div>
              <Facts
                rows={[
                  { label: "Email", value: user.email ?? "Not available" },
                  {
                    label: "Full name",
                    value: user.fullName ?? "Not provided",
                    hint: "Taken from your sign-in provider.",
                  },
                  { label: "Account created", value: dateOr(user.createdAt) },
                  { label: "Last sign-in", value: dateOr(user.lastSignInAt) },
                  {
                    label: "Email confirmed",
                    value: user.emailConfirmedAt
                      ? `Yes, on ${displayDate(user.emailConfirmedAt)}`
                      : "Not confirmed",
                  },
                  { label: "Sign-in method", value: signInMethod },
                  {
                    label: "Account ID",
                    value: <span className="mono">{user.id}</span>,
                    hint: "Your Supabase user ID. It identifies the scans, jobs and projects you own.",
                  },
                ]}
              />
              <p className="hint settings__note">
                Profile details are read from Supabase Auth and cannot be edited here.
              </p>
            </Section>
          </Reveal>

          <Reveal delay={0.04}>
            <Section id="security">
              <div className="settings__actions">
                <div className="settings__action">
                  <div className="settings__action-body">
                    <Sub icon={KeyRound}>Password</Sub>
                    <p className="settings__text">
                      {externalSignIn
                        ? `This account was created with ${signInMethod} sign-in. A reset email is only sent to accounts that have a password.`
                        : "A reset link lets you choose a new password. It is sent to the email address of this account."}
                    </p>
                    <NoticeLine notice={resetNotice} />
                  </div>
                  <div className="settings__action-buttons">
                    <button
                      type="button"
                      className="btn"
                      disabled={resetBusy || !user.email}
                      onClick={() => void sendReset()}
                    >
                      {resetBusy ? "Sending…" : "Send reset email"}
                    </button>
                  </div>
                </div>

                <div className="settings__action">
                  <div className="settings__action-body">
                    <Sub icon={Laptop}>Sessions</Sub>
                    <p className="settings__text">
                      Sign out of this device, or of every other device where you are signed in.
                      You stay signed in here.
                    </p>
                    <NoticeLine notice={othersNotice} />
                  </div>
                  <div className="settings__action-buttons">
                    <button type="button" className="btn btn-danger" onClick={logout}>
                      <LogOut aria-hidden="true" />
                      Sign out
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={othersBusy}
                      onClick={() => void signOutOthers()}
                    >
                      {othersBusy ? "Signing out…" : "Sign out other devices"}
                    </button>
                  </div>
                </div>
              </div>

              <Facts
                rows={[
                  {
                    label: "Signed-in devices",
                    value: <NotAvailable label="Not available" />,
                    hint: "Supabase Auth does not give this application a list of your sessions.",
                  },
                  {
                    label: "Two-factor authentication",
                    value: <NotAvailable label="Not implemented" />,
                    hint: "SecureScope AI does not offer two-factor authentication.",
                  },
                ]}
              />
            </Section>
          </Reveal>

          <Reveal delay={0.08}>
            <Section id="privacy">
              <Sub icon={UserRound}>Account data</Sub>
              <p className="settings__text">
                Your account is managed by Supabase Auth, which stores your email address and
                account identifiers. SecureScope AI never receives or stores your password.
              </p>

              <Sub icon={Lock}>Scan data</Sub>
              <p className="settings__text">
                Scans, findings, jobs and projects are stored in the Supabase PostgreSQL database
                of this deployment. Row level security restricts every row to the user who created
                it, and the API reads and writes your rows with your own access token.
              </p>
              <p className="settings__text">
                Deleting a scan removes the scan and its jobs from the database. Deleting a job or
                a project removes that row.
              </p>

              <Sub icon={Bot}>AI data processing (Leon AI)</Sub>
              {leonState === "loading" ? (
                <p className="settings__text">Checking whether Leon AI is available…</p>
              ) : null}
              {leonState === "unavailable" ? (
                <>
                  <p className="settings__text">
                    <NotAvailable label="Not available" />
                  </p>
                  <p className="settings__text">
                    This server does not provide Leon AI, so no data is sent to an AI provider.
                  </p>
                </>
              ) : null}
              {leonState === "ready" && leon && !leon.configured ? (
                <>
                  <p className="settings__text">
                    <NotAvailable label="Not configured" />
                  </p>
                  <p className="settings__text">{leon.setup_message}</p>
                  <p className="settings__text">
                    Until an AI provider is configured, no data is sent to one.
                  </p>
                </>
              ) : null}
              {leonState === "ready" && leon && leon.configured ? (
                <>
                  <p className="settings__text">
                    Leon AI is an optional assistant on the Leon page. Its answers are generated
                    by {leon.provider ?? "the AI provider"}
                    {leon.external
                      ? ", which is outside this deployment."
                      : ", which runs on the API host."}{" "}
                    Nothing is sent to it until you allow it: one choice covers your chat
                    messages and conversation history, the other covers a short summary of your
                    SecureScope data. Both are off until you turn them on. Leon sends only what
                    the question needs, never your complete scan history and never your access
                    token.
                  </p>
                  <LeonConsent
                    status={leon}
                    busy={consentBusy}
                    onChange={(purpose, next) => void changeConsent(purpose, next)}
                  />
                  <LeonDataUseNotice status={leon} />
                  <NoticeLine notice={consentNotice} />
                </>
              ) : null}
            </Section>
          </Reveal>

          <Reveal delay={0.12}>
            <Section id="preferences">
              <Facts
                rows={[
                  {
                    label: "Theme",
                    value: "Dark",
                    hint: "A light theme is not implemented.",
                  },
                  {
                    label: "Language",
                    value: "English",
                    hint: "Other languages are not implemented.",
                  },
                  {
                    label: "Notifications",
                    value: <NotAvailable label="Not available" />,
                    hint: "SecureScope AI does not send notifications. Scan and job status is shown on the Dashboard, Scans and Jobs pages.",
                  },
                ]}
              />
            </Section>
          </Reveal>

          <Reveal delay={0.16}>
            <Section id="about">
              <Facts
                rows={[
                  { label: "Application", value: APP_NAME },
                  { label: "Version", value: APP_VERSION },
                  { label: "Description", value: APP_DESCRIPTION },
                  { label: "Intended use", value: APP_INTENDED_USE },
                  {
                    label: "Technology",
                    value:
                      "React, TypeScript and Vite in the browser; Python and FastAPI on the server; Supabase PostgreSQL with row level security; Supabase Auth; Nmap for real scans.",
                  },
                  {
                    label: "Developer",
                    value: "Not recorded in the project metadata.",
                  },
                  {
                    label: "Source repository",
                    value: (
                      <OutLink href={REPOSITORY_URL}>
                        {REPOSITORY_URL.replace(/^https:\/\//, "")}
                      </OutLink>
                    ),
                  },
                ]}
              />
            </Section>
          </Reveal>

          <Reveal delay={0.2}>
            <Section id="help">
              <Sub icon={Info}>Documentation</Sub>
              <ul className="settings__list">
                <li>
                  <OutLink href={`${REPOSITORY_URL}/blob/main/README.md`}>Project README</OutLink>{" "}
                  — setup, API endpoints, security notes and limitations.
                </li>
                <li>
                  <OutLink href={`${REPOSITORY_URL}/blob/main/docs/DEPLOYMENT.md`}>
                    Deployment guide
                  </OutLink>{" "}
                  — environment variables, build and hosting.
                </li>
              </ul>

              <Sub icon={CircleHelp}>Using SecureScope AI</Sub>
              <ul className="settings__list">
                <li>
                  Start a demo assessment or a real scan from the Dashboard or the Scans page. A
                  real scan covers only the machine the API runs on.
                </li>
                <li>
                  Every scan runs as a background job. Follow it on the Jobs page.
                </li>
                <li>
                  Open a scan to read its findings, then download a CSV or PDF report.
                </li>
              </ul>

              <Sub icon={CircleHelp}>Support</Sub>
              <p className="settings__text">
                No support email address or contact form is published for this project.
              </p>
              <p className="settings__text">
                The public issue tracker of the source repository is the only contact channel:{" "}
                <OutLink href={`${REPOSITORY_URL}/issues`}>Issue tracker</OutLink>.
              </p>
            </Section>
          </Reveal>

          <Reveal delay={0.24}>
            <Section id="legal">
              <Facts
                rows={[
                  {
                    label: "Privacy policy",
                    value: <NotAvailable label="Not published" />,
                    hint: "The Privacy section of this page describes how the application handles data. It is not a legal privacy policy.",
                  },
                  {
                    label: "Terms of use",
                    value: <NotAvailable label="Not published" />,
                    hint: "SecureScope AI does not have published terms of use.",
                  },
                ]}
              />
              <p className="settings__text settings__note">{APP_INTENDED_USE}</p>
            </Section>
          </Reveal>
        </div>
      </div>
    </div>
  );
}
