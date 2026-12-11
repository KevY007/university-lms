import React from "react";
import Link from "next/link";
import { getButtonColor } from "../_lib/colors";
import Icon from "./Icon";
import type { ColorButtonKey } from "../_interfaces";

type Props = {
  label?: string | null;
  icon?: string;
  iconSize?: string | number;
  href?: string;
  target?: string;
  type?: string;
  color?: ColorButtonKey;
  className?: string;
  asAnchor?: boolean;
  small?: boolean;
  outline?: boolean;
  active?: boolean;
  disabled?: boolean;
  roundedFull?: boolean;
  isGrouped?: boolean;
  /** Accessible name, required for icon-only buttons. */
  ariaLabel?: string;
  title?: string;
  onClick?: (e: React.MouseEvent) => void;
};

export default function Button({
  label,
  icon,
  iconSize,
  href,
  target,
  type,
  color = "white",
  className = "",
  asAnchor = false,
  small = false,
  outline = false,
  active = false,
  disabled = false,
  roundedFull = false,
  onClick,
  ariaLabel,
  title,
  ...props
}: Props) {
  const componentClass = [
    "inline-flex",
    "justify-center",
    "items-center",
    "whitespace-nowrap",
    "transition-colors",
    "",
    "duration-150",
    "border font-medium max-sm:min-h-11",
    disabled ? "cursor-not-allowed" : "cursor-pointer",
    roundedFull ? "rounded-full" : "rounded-md",
    getButtonColor(color, outline, !disabled, active),
    className,
  ];

  if (props.isGrouped) {
    componentClass.push("mr-3 last:mr-0 mb-3");
  }

  if (!label && icon) {
    componentClass.push("p-1.5", "max-sm:min-w-11");
  } else if (small) {
    componentClass.push("text-sm", roundedFull ? "px-3 py-1" : "px-3 py-1.5");
  } else {
    componentClass.push("py-2", roundedFull ? "px-6" : "px-3");
  }

  if (disabled) {
    componentClass.push(outline ? "opacity-50" : "opacity-70");
  }

  const componentClassString = componentClass.join(" ");

  const componentChildren = (
    <>
      {icon && <Icon path={icon} size={iconSize} />}
      {label && <span className={small && icon ? "px-1" : "px-2"}>{label}</span>}
    </>
  );

  if (href && !disabled) {
    return (
      <Link href={href} target={target} className={componentClassString} aria-label={ariaLabel} title={title}>
        {componentChildren}
      </Link>
    );
  }

  return React.createElement(
    asAnchor ? "a" : "button",
    {
      className: componentClassString,
      type: type ?? "button",
      "aria-label": ariaLabel,
      title,
      target,
      disabled,
      onClick,
    },
    componentChildren,
  );
}
