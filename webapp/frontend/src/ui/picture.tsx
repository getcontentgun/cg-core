import { useEffect, useState } from "react";
import { Spinner } from "./button";

/** How often it is asked for once more, and how long it waits in between. */
const RETRIES = 3;
const PAUSE_MS = 5000;

interface PictureProps {
  src: string;
  /** Its width and height, such as 4:5, so that nothing moves when it arrives. */
  format: string;
  /** What it shows. Empty if that stands next to it. */
  alt: string;
  className?: string;
}

/** A picture that may have to be drawn first. */
export function Picture(props: PictureProps) {
  return <Attempts key={props.src} {...props} />;
}

function Attempts({ src, format, alt, className = "" }: PictureProps) {
  const [retry, setRetry] = useState(0);
  const [state, setState] = useState<"waiting" | "shown" | "failed">("waiting");
  const failed = state === "failed";
  const over = failed && retry === RETRIES;

  useEffect(() => {
    if (failed && !over) {
      const timer = setTimeout(() => {
        setRetry((before) => before + 1);
        setState("waiting");
      }, PAUSE_MS);
      return () => clearTimeout(timer);
    }
  }, [failed, over]);

  return (
    <div
      style={{ aspectRatio: format.replace(":", " / ") }}
      className={`relative overflow-hidden bg-hover ${className}`}
    >
      {!failed && (
        <img
          // The browser asks again only for another address.
          src={retry ? `${src}&retry=${retry}` : src}
          alt={alt}
          loading="lazy"
          onLoad={() => setState("shown")}
          onError={() => setState("failed")}
          className="absolute inset-0 size-full object-cover"
        />
      )}
      {state !== "shown" && (
        <span className="absolute inset-0 flex animate-late items-center justify-center text-sm text-muted">
          {over ? "Keine Vorschau" : <Spinner />}
        </span>
      )}
    </div>
  );
}
