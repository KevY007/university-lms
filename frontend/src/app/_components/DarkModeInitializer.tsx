"use client";

import { useEffect, useRef } from "react";
import { useAppDispatch, useAppSelector } from "../_stores/hooks";
import { setDarkMode } from "../_stores/darkModeSlice";

export default function DarkModeInitializer() {
  const dispatch = useAppDispatch();
  const darkMode = useAppSelector((state) => state.darkMode.isEnabled);
  const hasInitialized = useRef(false);

  // Initialize dark mode from localStorage on mount (only runs on client)
  // This MUST run first to sync Redux state with what the script already applied
  useEffect(() => {
    if (typeof window === "undefined" || hasInitialized.current) return;

    const saved = localStorage.getItem("darkMode");
    let finalDarkMode = false;

    if (saved !== null) {
      // If localStorage has a value, use it (user's saved preference)
      finalDarkMode = saved === "true";
    } else {
      // If no saved preference, check system preference
      // Also check DOM to see what script applied (script reads system preference)
      const htmlHasDark = document.documentElement.classList.contains("dark");
      const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
      
      // Use system preference (which the script also uses)
      // DOM state should match this, but we prioritize the actual preference check
      finalDarkMode = prefersDark;
      
      // If DOM doesn't match preference, sync it (shouldn't happen, but just in case)
      if (htmlHasDark !== finalDarkMode) {
        // Script should have applied the correct state, but if not, we'll fix it in the next effect
      }
    }

    // Update Redux store with the correct value
    // Only update if different to avoid unnecessary re-renders
    if (finalDarkMode !== darkMode) {
      dispatch(setDarkMode(finalDarkMode));
    }
    
    hasInitialized.current = true;
  }, [dispatch, darkMode]);

  // Apply dark mode classes when darkMode state changes (for user toggles)
  // This runs after initialization to sync DOM with Redux state
  useEffect(() => {
    if (typeof document === "undefined") return;
    
    // Wait for initialization to complete
    if (!hasInitialized.current) {
      // During initialization, don't modify DOM - let the script handle it
      // We'll sync after initialization
      return;
    }

    const html = document.documentElement;
    const body = document.body;
    const htmlHasDark = html.classList.contains("dark");

    // Sync DOM with Redux state (only if they don't match)
    if (darkMode && !htmlHasDark) {
      // State says dark, but DOM says light - apply dark mode
      html.classList.add("dark", "dark-scrollbars-compat");
      body.classList.add("dark-scrollbars");
    } else if (!darkMode && htmlHasDark) {
      // State says light, but DOM says dark - remove dark mode
      html.classList.remove("dark", "dark-scrollbars-compat");
      body.classList.remove("dark-scrollbars");
    }
    // If state matches DOM, do nothing (script already applied correct state)
  }, [darkMode]);

  return null;
}

