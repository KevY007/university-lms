import {
  mdiAccountCircle,
  mdiMonitor,
  mdiSchool,
  mdiAccountGroup,
  mdiBookEducation,
  mdiFingerprint,
  mdiAccountCheck,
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
      href: "/profile",
      label: "Profile",
      icon: mdiAccountCircle,
    },
    {
      href: "/schedule",
      label: "Schedule",
      icon: mdiCalendar,
    },
  ];

  // Role-specific menu items - all roles use the same /courses route
  if (role === "Admin") {
    return [
      ...baseMenu,
      {
        href: "/dashboard/admin/semester-config",
        label: "Semester Config",
        icon: mdiCog,
      },
      {
        href: "/users",
        label: "Users",
        icon: mdiAccountGroup,
      },
      {
        href: "/courses",
        label: "Courses",
        icon: mdiSchool,
      },
      {
        href: "/dashboard/admin/rooms",
        label: "Rooms",
        icon: mdiDoorOpen,
      },
      {
        href: "/dashboard/forensics",
        label: "Forensics Analysis",
        icon: mdiFingerprint,
      },
      {
        href: "/dashboard/admin/baseline-management",
        label: "Baseline Management",
        icon: mdiAccountCheck,
      },
      {
        href: "/dashboard/admin/audit-logs",
        label: "Audit Logs",
        icon: mdiShieldAccount,
      },
      {
        href: "/dashboard/admin/teacher-reviews",
        label: "Teacher Reviews",
        icon: mdiStarCircle,
      },
    ];
  } else if (role === "Faculty") {
    return [
      ...baseMenu,
      {
        href: "/courses",
        label: "Courses",
        icon: mdiBookEducation,
      },
      {
        href: "/dashboard/forensics",
        label: "Forensics Analysis",
        icon: mdiFingerprint,
      },
    ];
  } else if (role === "Student") {
    return [
      ...baseMenu,
      {
        href: "/dashboard/student/registration",
        label: "Self Registration",
        icon: mdiBookPlus,
      },
      {
        href: "/courses",
        label: "Courses",
        icon: mdiBookEducation,
      },
      {
        href: "/dashboard/handwriting/enroll",
        label: "Handwriting Enrollment",
        icon: mdiFingerprint,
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
    {
      icon: mdiThemeLightDark,
      label: "Light/Dark",
      isDesktopNoLabel: true,
      isToggleLightDark: true,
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

