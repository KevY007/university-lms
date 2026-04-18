import React, { ReactNode } from "react";
import Avatar from "boring-avatars";

type Props = {
  name: string;
  variant?: "beam" | "marble" | "pixel" | "sunset" | "ring" | "bauhaus";
  size?: number;
  className?: string;
  children?: ReactNode;
};

export default function UserAvatar({
  name,
  variant = "beam",
  size = 40,
  className = "",
  children,
}: Props) {
  return (
    <div className={className}>
      <Avatar
        name={name}
        variant={variant}
        size={size}
        colors={["#264653", "#2A9D8F", "#E9C46A", "#F4A261", "#E76F51"]}
      />
      {children}
    </div>
  );
}
