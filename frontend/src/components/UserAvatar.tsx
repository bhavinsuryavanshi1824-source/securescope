import { useState } from "react";

import type { User } from "../auth-context";
import { initials } from "../theme";

// The picture the sign-in provider supplied, or the initials of the email
// address. The parent keys this element by the picture address, so a new
// address starts again with a picture that has not failed to load.
export function UserAvatar({ user, className = "" }: { user: User; className?: string }) {
  const [failed, setFailed] = useState(false);
  const classes = ["avatar", className].filter(Boolean).join(" ");
  if (user.avatarUrl && !failed) {
    return (
      <img
        className={classes}
        src={user.avatarUrl}
        alt=""
        referrerPolicy="no-referrer"
        onError={() => setFailed(true)}
      />
    );
  }
  return (
    <span className={classes} aria-hidden="true">
      {initials(user.email || user.id)}
    </span>
  );
}
