import { useEffect, useId, useRef, useState } from "react";

import { LogOut, Settings, UserRound } from "lucide-react";

import type { User } from "../auth-context";
import type { SettingsSection } from "../settings";
import { UserAvatar } from "./UserAvatar";

type Props = {
  user: User;
  // Opens the Settings page, at one section when one is named.
  onOpenSettings: (section?: SettingsSection) => void;
  onLogout: () => void;
};

// The circular profile button in the top bar and the dropdown it opens:
// the signed-in email, Settings, Account information and Logout.
//
// The dropdown is a disclosure: the button carries aria-expanded and
// aria-controls, and the entries are ordinary buttons in the tab order. The
// arrow keys, Home and End move between the entries as well.
export function ProfileMenu({ user, onOpenSettings, onLogout }: Props) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const items = useRef<Array<HTMLButtonElement | null>>([]);
  // Where focus goes when the dropdown opens: an index, or -1 for the last entry.
  const firstIndex = useRef(0);
  const menuId = useId();
  const label = user.email || user.id;

  const openMenu = (index: number) => {
    firstIndex.current = index;
    setOpen(true);
  };

  const choose = (section?: SettingsSection) => {
    setOpen(false);
    onOpenSettings(section);
  };

  // Focus moves into the dropdown when it opens.
  useEffect(() => {
    if (!open) return;
    const list = items.current;
    (firstIndex.current >= 0 ? list[firstIndex.current] : list[list.length - 1])?.focus();
  }, [open]);

  // An open dropdown closes when the pointer goes down outside it, when
  // Escape is pressed (focus returns to the button), or when focus leaves it,
  // which is what happens when Tab moves past the last entry.
  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: Event) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      triggerRef.current?.focus();
    };
    const onFocusIn = (event: FocusEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("focusin", onFocusIn);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("focusin", onFocusIn);
    };
  }, [open]);

  const onMenuKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    const list = items.current;
    const current = list.indexOf(document.activeElement as HTMLButtonElement);
    const move = (to: number) => {
      event.preventDefault();
      list[((to % list.length) + list.length) % list.length]?.focus();
    };
    switch (event.key) {
      case "ArrowDown":
        move(current + 1);
        break;
      case "ArrowUp":
        move(current < 0 ? -1 : current - 1);
        break;
      case "Home":
        move(0);
        break;
      case "End":
        move(-1);
        break;
    }
  };

  return (
    <div className="profile" ref={rootRef}>
      <button
        ref={triggerRef}
        type="button"
        className="profile__trigger"
        aria-label={`Account menu for ${label}`}
        aria-expanded={open}
        aria-controls={menuId}
        title={label}
        onClick={() => (open ? setOpen(false) : openMenu(0))}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown") {
            event.preventDefault();
            openMenu(0);
          } else if (event.key === "ArrowUp") {
            event.preventDefault();
            openMenu(-1);
          }
        }}
      >
        <UserAvatar key={user.avatarUrl} user={user} className="profile__avatar" />
      </button>

      <div
        id={menuId}
        className="profile__menu"
        role="group"
        aria-label="Account"
        hidden={!open}
        onKeyDown={onMenuKeyDown}
      >
        <div className="profile__header">
          <UserAvatar
            key={user.avatarUrl}
            user={user}
            className="profile__avatar profile__avatar--lg"
          />
          <div className="profile__identity">
            <div className="profile__email" title={label}>
              {label}
            </div>
            <div className="profile__status">Signed in</div>
          </div>
        </div>

        <button
          type="button"
          className="profile__item"
          ref={(node) => {
            items.current[0] = node;
          }}
          onClick={() => choose()}
        >
          <Settings aria-hidden="true" />
          Settings
        </button>
        <button
          type="button"
          className="profile__item"
          ref={(node) => {
            items.current[1] = node;
          }}
          onClick={() => choose("account")}
        >
          <UserRound aria-hidden="true" />
          Account information
        </button>

        <div className="profile__divider" aria-hidden="true" />

        <button
          type="button"
          className="profile__item profile__item--danger"
          ref={(node) => {
            items.current[2] = node;
          }}
          onClick={onLogout}
        >
          <LogOut aria-hidden="true" />
          Logout
        </button>
      </div>
    </div>
  );
}
