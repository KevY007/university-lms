import React, { ReactNode } from "react";
import CardBoxComponentBody from "./Component/Body";
import CardBoxComponentFooter from "./Component/Footer";

type Props = {
  rounded?: string;
  flex?: string;
  className?: string;
  hasComponentLayout?: boolean;
  hasTable?: boolean;
  isHoverable?: boolean;
  isModal?: boolean;
  children: ReactNode;
  footer?: ReactNode;
  onClick?: (e: React.MouseEvent) => void;
};

export default function CardBox({
  rounded = "rounded-xl",
  flex = "flex-col",
  className = "",
  hasComponentLayout = false,
  hasTable = false,
  isHoverable = false,
  isModal = false,
  children,
  footer,
  onClick,
}: Props) {
  const componentClass = [
    "bg-white flex border border-gray-200",
    className,
    rounded,
    flex,
  ];

  if (isHoverable) {
    componentClass.push("hover:border-gray-400 transition-colors duration-150");
  }

  return React.createElement(
    "div",
    { className: componentClass.join(" "), onClick },
    hasComponentLayout ? (
      children
    ) : (
      <>
        <CardBoxComponentBody noPadding={hasTable}>{children}</CardBoxComponentBody>
        {footer && <CardBoxComponentFooter>{footer}</CardBoxComponentFooter>}
      </>
    ),
  );
}
