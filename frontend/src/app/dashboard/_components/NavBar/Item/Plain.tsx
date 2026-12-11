import React, { ReactNode } from "react";

type Props = {
  display?: string;
  useMargin?: boolean;
  children: ReactNode;
  /** Required for icon-only items so assistive tech can name them. */
  ariaLabel?: string;
  onClick?: (e: React.MouseEvent) => void;
};

export default function NavBarItemPlain({
  display = "flex",
  useMargin = false,
  onClick,
  ariaLabel,
  children,
}: Props) {
  const classAddon = `${display} navbar-item-label ${useMargin ? "my-2 mx-3" : "min-h-11 min-w-11 justify-center px-3"}`;

  return (
    <button type="button" aria-label={ariaLabel} className={`items-center cursor-pointer ${classAddon}`} onClick={onClick}>
      {children}
    </button>
  );
}
