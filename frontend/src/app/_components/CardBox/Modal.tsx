"use client";

import { mdiClose } from "@mdi/js";
import { ReactNode, useEffect, useId, useRef } from "react";
import type { ColorButtonKey } from "../../_interfaces";
import Button from "../Button";
import Buttons from "../Buttons";
import CardBox from ".";
import CardBoxComponentTitle from "./Component/Title";
import OverlayLayer from "../OverlayLayer";

type Props = {
  title: string;
  buttonColor: ColorButtonKey;
  buttonLabel: string;
  isActive: boolean;
  children: ReactNode;
  onConfirm: () => void;
  onCancel?: () => void;
  size?: "normal" | "large";
  isDisabled?: boolean;
  /** For info-only dialogs whose single button already closes them; the header X and Escape still work. */
  hideCancel?: boolean;
};

const CardBoxModal = ({
  title,
  buttonColor,
  buttonLabel,
  isActive,
  children,
  onConfirm,
  onCancel,
  size = "normal",
  isDisabled = false,
  hideCancel = false,
}: Props) => {
  const titleId = useId();
  const panelRef = useRef<HTMLDivElement>(null);

  // Escape closes; focus moves into the dialog on open and returns to the opener on close.
  useEffect(() => {
    if (!isActive) return;
    const opener = document.activeElement as HTMLElement | null;
    panelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && onCancel) onCancel();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      opener?.focus?.();
    };
  }, [isActive, onCancel]);

  if (!isActive) {
    return null;
  }

  const sizeClasses = size === "large"
    ? "w-[95vw] md:w-11/12 lg:w-10/12 xl:w-5/6 max-w-7xl"
    : "w-[95vw] md:w-4/5 lg:w-3/4 xl:w-2/3 max-w-3xl";

  return (
    <OverlayLayer onClick={onCancel} className={onCancel ? "cursor-pointer" : ""}>
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className={`z-50 flex max-h-[calc(100dvh-40px)] cursor-auto flex-col rounded-xl border border-gray-300 bg-white shadow-xl outline-none animate-fade-in ${sizeClasses}`}
      >
        <div className="flex items-start justify-between gap-4 border-b border-gray-200 px-5 py-4 sm:px-6">
          <h2 id={titleId} className="text-xl font-semibold text-ink">{title}</h2>
          {!!onCancel && (
            <Button icon={mdiClose} color="whiteDark" onClick={onCancel} small ariaLabel="Close dialog" title="Close" />
          )}
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto px-5 py-4 sm:px-6">{children}</div>

        <div className="border-t border-gray-200 px-5 py-3 sm:px-6">
          <Buttons>
            <Button label={buttonLabel} color={buttonColor} onClick={onConfirm} disabled={isDisabled} isGrouped />
            {!!onCancel && !hideCancel && <Button label="Cancel" color="white" onClick={onCancel} isGrouped />}
          </Buttons>
        </div>
      </div>
    </OverlayLayer>
  );
};

export default CardBoxModal;
