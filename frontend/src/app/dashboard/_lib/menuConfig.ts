import {
  mdiAccountCircle,
  mdiMonitor,
  mdiSchool,
  mdiAccountGroup,
  mdiBookEducation,
} from "@mdi/js";
import {
  mdiAccount,
  mdiCogOutline,
  mdiEmail,
  mdiLogout,
  mdiThemeLightDark,
} from "@mdi/js";
import { MenuAsideItem, MenuNavBarItem } from "../../_interfaces";
import { User } from "@/lib/api";

export function getMenuAside(role: User['role']): MenuAsideItem[] {
  const baseMenu: MenuAsideItem[] = [
    {
      href: "/dashboard",
      icon: mdiMonitor,
      label: "Dashboard",
    },
    {
      href: "/dashboard/profile",
      label: "Profile",
      icon: mdiAccountCircle,
    },
  ];

  // Role-specific menu items
  if (role === "Admin") {
    return [
      ...baseMenu,
      {
        href: "/dashboard/users",
        label: "Users",
        icon: mdiAccountGroup,
      },
      {
        href: "/dashboard/courses",
        label: "Courses",
        icon: mdiSchool,
      },
    ];
  } else if (role === "Faculty" || role === "Student") {
    return [
      ...baseMenu,
      {
        href: "/dashboard/courses",
        label: "Courses",
        icon: mdiBookEducation,
      },
    ];
  }

  return baseMenu;
}

export function getMenuNavBar(role: User['role']): MenuNavBarItem[] {
  const baseMenu: MenuNavBarItem[] = [
    {
      isCurrentUser: true,
      menu: [
        {
          icon: mdiAccount,
          label: "My Profile",
          href: "/dashboard/profile",
        },
        {
          icon: mdiCogOutline,
          label: "Settings",
        },
        {
          icon: mdiEmail,
          label: "Messages",
        },
        {
          isDivider: true,
        },
        {
          icon: mdiLogout,
          label: "Log Out",
          isLogout: true,
        },
      ],
    },
    {
      icon: mdiThemeLightDark,
      label: "Light/Dark",
      isDesktopNoLabel: true,
      isToggleLightDark: true,
    },
    {
      icon: mdiLogout,
      label: "Log out",
      isDesktopNoLabel: true,
      isLogout: true,
    },
  ];

  // Role-specific navbar items can be added here if needed
  // For now, all roles have the same navbar
  return baseMenu;
}

