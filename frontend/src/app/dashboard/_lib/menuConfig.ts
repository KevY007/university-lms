import {
  mdiAccountCircle,
  mdiMonitor,
  mdiSchool,
  mdiAccountGroup,
  mdiBookEducation,
  mdiCalendar,
  mdiCog,
  mdiBookPlus,
  mdiShieldAccount,
  mdiStarCircle,
  mdiDoorOpen,
} from "@mdi/js";
import {
  mdiAccount,
  mdiCogOutline,
  mdiEmail,
  mdiLogout,
  mdiDomain,
} from "@mdi/js";
import { MenuAsideItem, MenuNavBarItem } from "../../_interfaces";
import { User } from "@/lib/api";

export function getMenuAside(role: User['role']): MenuAsideItem[] {
  const home: MenuAsideItem[] = [
    { href: "/dashboard", icon: mdiMonitor, label: "Home" },
  ];

  if (role === "Admin") {
    return [
      ...home,
      { section: "Teaching", label: "" },
      { href: "/courses", label: "Courses", icon: mdiSchool },
      { href: "/schedule", label: "Timetable", icon: mdiCalendar },
      { section: "People", label: "" },
      { href: "/users", label: "Members", icon: mdiAccountGroup },
      { href: "/dashboard/admin/teacher-reviews", label: "Teacher reviews", icon: mdiStarCircle },
      { section: "Institution", label: "" },
      { href: "/dashboard/admin/rooms", label: "Rooms", icon: mdiDoorOpen },
      { href: "/dashboard/admin/settings", label: "Settings", icon: mdiCog },
      { href: "/dashboard/admin/audit-logs", label: "Activity log", icon: mdiShieldAccount },
    ];
  } else if (role === "Faculty") {
    return [
      ...home,
      { section: "Teaching", label: "" },
      { href: "/courses", label: "My courses", icon: mdiBookEducation },
      { href: "/schedule", label: "Timetable", icon: mdiCalendar },
    ];
  } else if (role === "Student") {
    return [
      ...home,
      { section: "Study", label: "" },
      { href: "/courses", label: "My courses", icon: mdiBookEducation },
      { href: "/schedule", label: "Timetable", icon: mdiCalendar },
      { href: "/dashboard/student/registration", label: "Join a course", icon: mdiBookPlus },
    ];
  }

  return home;
}

/** Navigation for the people who operate the whole service, separate from any institution. */
export function getPlatformMenu(): MenuAsideItem[] {
  return [
    { href: "/platform", icon: mdiMonitor, label: "Overview" },
    { section: "Service", label: "" },
    { href: "/platform/institutions", label: "Institutions", icon: mdiDomain },
    { href: "/platform/settings", label: "Platform settings", icon: mdiCog },
    { href: "/platform/audit-log", label: "Audit log", icon: mdiShieldAccount },
  ];
}

export function getMenuNavBar(role: User['role']): MenuNavBarItem[] {
  const baseMenu: MenuNavBarItem[] = [
    {
      isCurrentUser: true,
      menu: [
        {
          icon: mdiAccount,
          label: "Profile and password",
          href: "/profile",
        },
        // {
        //   icon: mdiCogOutline,
        //   label: "Settings",
        // },
        // {
        //   icon: mdiEmail,
        //   label: "Messages",
        // },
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
    // {
    //   icon: mdiLogout,
    //   label: "Log out",
    //   isDesktopNoLabel: true,
    //   isLogout: true,
    // },
  ];

  // Role-specific navbar items can be added here if needed
  // For now, all roles have the same navbar
  return baseMenu;
}

