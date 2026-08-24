"use client";

import React, { ReactNode, useEffect, useState } from "react";
import { mdiForwardburger, mdiBackburger, mdiMenu } from "@mdi/js";
import Icon from "../_components/Icon";
import NavBar from "../dashboard/_components/NavBar";
import NavBarItemPlain from "../dashboard/_components/NavBar/Item/Plain";
import AsideMenu from "../dashboard/_components/AsideMenu";
import FooterBar from "../dashboard/_components/FooterBar";
import FormField from "../_components/FormField";
import { Field, Form, Formik } from "formik";
import { useRouter, usePathname } from "next/navigation";
import { isAuthenticated, fetchUser, User } from "@/lib/api";
import { getMenuAside, getMenuNavBar } from "../dashboard/_lib/menuConfig";
import { useAppDispatch } from "../_stores/hooks";
import { setUser as setReduxUser } from "../_stores/mainSlice";

type Props = {
  children: ReactNode;
};

export default function CoursesLayout({ children }: Props) {
  const [isAsideMobileExpanded, setIsAsideMobileExpanded] = useState(false);
  const [isAsideLgActive, setIsAsideLgActive] = useState(false);
  const [isAuthorized, setIsAuthorized] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const router = useRouter();
  const pathname = usePathname();
  const dispatch = useAppDispatch();
  const isChatroom = pathname?.endsWith("/chatroom");

  useEffect(() => {
    // Check authentication in useEffect to avoid router.push during render
    const checkAuth = async () => {
      if (typeof window === 'undefined') return;
      
      if (!isAuthenticated()) {
        router.push("/login");
        return;
      }

      try {
        // Fetch user to get role for menu configuration
        const userData = await fetchUser();
        setUser(userData);
        setIsAuthorized(true);

        // Update Redux store with user data
        const displayName = userData.first_name || userData.last_name
          ? `${userData.first_name || ''} ${userData.last_name || ''}`.trim()
          : userData.email;
        dispatch(setReduxUser({ name: displayName, email: userData.email }));
      } catch (error) {
        // Silently redirect to login - this is expected when not authenticated
        router.push("/login");
      }
    };

    checkAuth();
  }, [router, dispatch]);

  // Don't render anything until authenticated
  if (!isAuthorized || !user) {
    return null;
  }

  // Get role-based menus
  const menuAside = getMenuAside(user.role);
  const menuNavBar = getMenuNavBar(user.role);

  const handleRouteChange = () => {
    setIsAsideMobileExpanded(false);
    setIsAsideLgActive(false);
  };

  const layoutAsidePadding = "xl:pl-60";

  return (
    <div className={`overflow-hidden lg:overflow-visible`}>
      <div
        className={`${layoutAsidePadding} ${
          isAsideMobileExpanded ? "ml-60 lg:ml-0" : ""
        } min-h-screen w-screen bg-gray-50 pt-14 transition-(--transition-position) lg:w-auto dark:bg-slate-800 dark:text-slate-100`}
      >
        <NavBar
          menu={menuNavBar}
          className={`${layoutAsidePadding} ${isAsideMobileExpanded ? "ml-60 lg:ml-0" : ""}`}
        >
          <NavBarItemPlain
            display="flex lg:hidden"
            onClick={() => setIsAsideMobileExpanded(!isAsideMobileExpanded)}
          >
            <Icon path={isAsideMobileExpanded ? mdiBackburger : mdiForwardburger} size="24" />
          </NavBarItemPlain>
          <NavBarItemPlain
            display="hidden lg:flex xl:hidden"
            onClick={() => setIsAsideLgActive(true)}
          >
            <Icon path={mdiMenu} size="24" />
          </NavBarItemPlain>
          <NavBarItemPlain useMargin>
            <Formik
              initialValues={{
                search: "",
              }}
              onSubmit={(values) => alert(JSON.stringify(values, null, 2))}
            >
              <Form>
                <FormField isBorderless isTransparent>
                  {({ className }) => (
                    <Field name="search" placeholder="Search" className={className} />
                  )}
                </FormField>
              </Form>
            </Formik>
          </NavBarItemPlain>
        </NavBar>
        <AsideMenu
          isAsideMobileExpanded={isAsideMobileExpanded}
          isAsideLgActive={isAsideLgActive}
          menu={menuAside}
          onAsideLgClose={() => setIsAsideLgActive(false)}
          onRouteChange={handleRouteChange}
        />
        {children}
        {!isChatroom && (
          <FooterBar>
            The future of education
          </FooterBar>
        )}
      </div>
    </div>
  );
}

