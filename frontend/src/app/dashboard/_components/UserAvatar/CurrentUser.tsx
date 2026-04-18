import React, { ReactNode } from "react";
import { useAppSelector } from "../../../_stores/hooks";
import UserAvatar from ".";

type Props = {
  className?: string;
  children?: ReactNode;
  size?: number
};

export default function UserAvatarCurrentUser({ className = "", size=96, children }: Props) {
  const userName = useAppSelector((state) => state.main.userName);

  return (
    <UserAvatar name={userName ?? "User"} variant="beam" size={size} className={className}>
      {children}
    </UserAvatar>
  );
}
