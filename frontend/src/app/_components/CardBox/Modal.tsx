import { mdiClose } from "@mdi/js";
import { ReactNode } from "react";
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
};

const CardBoxModal = ({
  title,
  buttonColor,
  buttonLabel,
  isActive,
  children,
  onConfirm,
  onCancel,
}: Props) => {
  if (!isActive) {
    return null;
  }

  return (
    <OverlayLayer onClick={onCancel} className={onCancel ? "cursor-pointer" : ""}>
      <CardBox
        className={`z-50 max-h-[calc(100dvh-80px)] w-11/12 animate-fade-in shadow-lg transition-transform md:w-4/5 lg:w-3/4 xl:w-2/3 flex flex-col`}
        isModal
      >
        <CardBoxComponentTitle title={title}>
          {!!onCancel && (
            <Button icon={mdiClose} color="whiteDark" onClick={onCancel} small roundedFull />
          )}
        </CardBoxComponentTitle>

        <div className="flex-1 space-y-3 overflow-y-auto max-h-[calc(100vh-250px)] px-6 pb-4">{children}</div>
        
        <div className="border-t dark:border-slate-700 p-4">
          <Buttons>
            <Button label={buttonLabel} color={buttonColor} onClick={onConfirm} isGrouped />
            {!!onCancel && (
              <Button label="Cancel" color={buttonColor} outline onClick={onCancel} isGrouped />
            )}
          </Buttons>
        </div>
      </CardBox>
    </OverlayLayer>
  );
};

export default CardBoxModal;
