"use client";

import React from "react";
import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { mdiChevronUp, mdiChevronDown } from "@mdi/js";
import Divider from "../../../../_components/Divider";
import Icon from "../../../../_components/Icon";
import UserAvatarCurrentUser from "../../UserAvatar/CurrentUser";
import NavBarMenuList from "../MenuList";
import { useAppDispatch, useAppSelector } from "../../../../_stores/hooks";
import { MenuNavBarItem } from "../../../../_interfaces";
import { clearUser } from "../../../../_stores/mainSlice";
import { logout } from "@/lib/api";

type Props = {
  item: MenuNavBarItem;
  onRouteChange: () => void;
};

export default function NavBarItem({ item, ...props }: Props) {
  const dispatch = useAppDispatch();
  const router = useRouter();

  const userName = useAppSelector((state) => state.main.userName);

  const [isDropdownActive, setIsDropdownActive] = useState(false);

  const componentClass = [
    "block lg:flex items-center relative cursor-pointer",
    isDropdownActive
      ? `navbar-item-label-active `
      : `navbar-item-label  `,
    item.menu ? "lg:py-2 lg:px-3" : "py-2 px-3",
    item.isDesktopNoLabel ? "lg:w-16 lg:justify-center" : "",
  ].join(" ");

  const itemLabel = item.isCurrentUser ? userName : item.label;

  const handleMenuClick = () => {
    if (item.menu) {
      setIsDropdownActive(!isDropdownActive);
    }

    if (item.isLogout) {
      logout();
      dispatch(clearUser()); // Clear user from Redux and localStorage
      router.push("/login");
      props.onRouteChange();
    }
  };

  const NavBarItemComponentContents = (
    <>
      <div
        className={`flex items-center ${
          item.menu
            ? "bg-gray-100 p-3 lg:bg-transparent lg:p-0  "
            : ""
        }`}
        onClick={handleMenuClick}
        {...(item.menu || item.isLogout
          ? {
              role: "button",
              tabIndex: 0,
              "aria-expanded": item.menu ? isDropdownActive : undefined,
              "aria-haspopup": item.menu ? ("menu" as const) : undefined,
              onKeyDown: (e: React.KeyboardEvent) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  handleMenuClick();
                }
              },
            }
          : {})}
      >
        {item.isCurrentUser && <UserAvatarCurrentUser size={40} className="mr-3 inline-flex h-9 w-9" />}
        {item.icon && <Icon path={item.icon} className="transition-colors" />}
        <span
          className={`px-2 transition-colors ${
            item.isDesktopNoLabel && item.icon ? "lg:hidden" : ""
          }`}
        >
          {itemLabel}
        </span>
        {item.menu && (
          <Icon
            path={isDropdownActive ? mdiChevronUp : mdiChevronDown}
            className="hidden transition-colors lg:inline-flex"
          />
        )}
      </div>
      {item.menu && (
        <div
          className={`${
            !isDropdownActive ? "lg:hidden" : ""
          } border-b border-gray-100 text-sm lg:absolute lg:top-full lg:left-0 lg:z-20 lg:min-w-full lg:rounded-lg lg:border lg:bg-white lg:shadow-lg  `}
        >
          <NavBarMenuList menu={item.menu} onRouteChange={props.onRouteChange} />
        </div>
      )}
    </>
  );

  if (item.isDivider) {
    return <Divider navBar />;
  }

  if (item.href && !item.isLogout) {
    return (
      <Link
        href={item.href}
        target={item.target}
        className={componentClass}
        onClick={props.onRouteChange}
      >
        {NavBarItemComponentContents}
      </Link>
    );
  }

  if (item.isLogout) {
    return (
      <div className={componentClass} onClick={handleMenuClick}>
        {NavBarItemComponentContents}
      </div>
    );
  }

  return <div className={componentClass}>{NavBarItemComponentContents}</div>;
}
