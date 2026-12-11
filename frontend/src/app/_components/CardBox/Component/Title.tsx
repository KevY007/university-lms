import React, { ReactNode } from "react";

type Props = {
  title: string;
  children?: ReactNode;
};

const CardBoxComponentTitle = ({ title, children }: Props) => {
  return (
    <div className="mb-3 flex items-center justify-between">
      <h2 className="text-xl font-semibold">{title}</h2>
      {children}
    </div>
  );
};

export default CardBoxComponentTitle;
