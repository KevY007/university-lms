export type UserPayloadObject = {
  name: string;
  email: string;
};

export type MenuAsideItem = {
  /** When set, the item is a non-clickable group heading and only `section` is used. */
  section?: string;
  label: string;
  icon?: string;
  href?: string;
  target?: string;
  color?: ColorButtonKey;
  isLogout?: boolean;
  menu?: MenuAsideItem[];
};

export type MenuNavBarItem = {
  label?: string;
  icon?: string;
  href?: string;
  target?: string;
  isDivider?: boolean;
  isLogout?: boolean;
  isDesktopNoLabel?: boolean;
  isCurrentUser?: boolean;
  menu?: MenuNavBarItem[];
};

export type ColorKey = "white" | "light" | "contrast" | "success" | "danger" | "warning" | "info";

export type ColorButtonKey =
  | "white"
  | "whiteDark"
  | "lightDark"
  | "contrast"
  | "success"
  | "danger"
  | "warning"
  | "info"
  | "void";

export type TrendType = "up" | "down" | "success" | "danger" | "warning" | "info";
