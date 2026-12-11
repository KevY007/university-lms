"use client";

import React from "react";
import CardBoxModal from "../../../_components/CardBox/Modal";

type Props = {
  isActive: boolean;
  title: string;
  message: React.ReactNode;
  confirmLabel?: string;
  danger?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
};

/** In-page replacement for window.confirm(): names the consequence, focus-trapped via the shared dialog. */
export default function ConfirmDialog({ isActive, title, message, confirmLabel = "Confirm", danger = false, busy = false, onConfirm, onCancel }: Props) {
  return (
    <CardBoxModal
      title={title}
      buttonColor={danger ? "danger" : "info"}
      buttonLabel={busy ? "Working…" : confirmLabel}
      isActive={isActive}
      isDisabled={busy}
      onConfirm={onConfirm}
      onCancel={onCancel}
    >
      <div className="text-sm text-gray-800">{message}</div>
    </CardBoxModal>
  );
}
