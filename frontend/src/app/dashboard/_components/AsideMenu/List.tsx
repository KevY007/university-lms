import React from "react";
import { MenuAsideItem } from "../../../_interfaces";
import AsideMenuItem from "./Item";

type Props = {
  menu: MenuAsideItem[];
  isDropdownList?: boolean;
  className?: string;
  onRouteChange: () => void;
};

export default function AsideMenuList({
  menu,
  isDropdownList = false,
  className = "",
  ...props
}: Props) {
  return (
    <ul className={className}>
      {menu.map((item, index) =>
        item.section ? (
          <li
            key={index}
            role="presentation"
            className="px-5 pt-5 pb-1 text-xs font-semibold tracking-wide text-gray-600 uppercase"
          >
            {item.section}
          </li>
        ) : (
        <AsideMenuItem
          key={index}
          item={item}
          isDropdownList={isDropdownList}
          onRouteChange={props.onRouteChange}
        />
        ),
      )}
    </ul>
  );
}
