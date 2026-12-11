import React, { ReactNode } from "react";
import { containerMaxW } from "../../_lib/config";

type Props = {
  children?: ReactNode;
};

export default function FooterBar({ children }: Props) {
  const year = new Date().getFullYear();

  return (
    <footer className={`px-6 py-4 text-sm text-gray-600 ${containerMaxW}`}>
      <div className="block items-center justify-between md:flex">
        <div className="mb-6 text-center md:mb-0 md:text-left">
          <span className="font-semibold text-gray-700">&copy;{year} UniLMS</span>
          {` `}
          {children}
        </div>
      </div>
    </footer>
  );
}
