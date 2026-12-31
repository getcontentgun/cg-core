import { buttonClass, type Look } from "../ui/button";
import { useSession } from "./session";

interface MailLinkProps {
  /** What it is about. The company follows by itself. */
  subject: string;
  /** If it looks like a button. */
  look?: Look;
  children: string;
}

/** Begins a mail to whoever runs this ContentGun. */
export function MailLink({ subject, look, children }: MailLinkProps) {
  const { contact, tenant } = useSession().me;
  const about = [subject, tenant?.company || tenant?.name].filter(Boolean).join(", ");
  return (
    <a
      href={`mailto:${contact}?subject=${encodeURIComponent(about)}`}
      className={look && buttonClass(look)}
    >
      {children}
    </a>
  );
}
