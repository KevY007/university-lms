import { createSlice, PayloadAction } from "@reduxjs/toolkit";

interface DarkModeState {
  isEnabled: boolean;
}

// Initialize as false - will be set by DarkModeInitializer
const initialState: DarkModeState = {
  isEnabled: false,
};

export const styleSlice = createSlice({
  name: "darkMode",
  initialState,
  reducers: {
    setDarkMode: (state, action: PayloadAction<boolean | null>) => {
      state.isEnabled = action.payload !== null ? action.payload : !state.isEnabled;

      // Persist dark mode setting to localStorage
      // Note: Class application is handled by DarkModeInitializer to avoid hydration issues
      if (typeof window !== "undefined") {
        localStorage.setItem("darkMode", state.isEnabled ? "true" : "false");
      }
    },
  },
});

// Action creators are generated for each case reducer function
export const { setDarkMode } = styleSlice.actions;

export default styleSlice.reducer;
