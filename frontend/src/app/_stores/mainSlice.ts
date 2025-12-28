import { createSlice, PayloadAction } from "@reduxjs/toolkit";
import { UserPayloadObject } from "../_interfaces";

interface MainState {
  userName: string;
  userEmail: null | string;
  isFieldFocusRegistered: boolean;
}

// Load user data from localStorage if available
const loadUserFromStorage = () => {
  if (typeof window !== 'undefined') {
    const savedUser = localStorage.getItem('userData');
    if (savedUser) {
      try {
        return JSON.parse(savedUser);
      } catch (e) {
        console.error('Failed to parse stored user data:', e);
      }
    }
  }
  return { userName: "", userEmail: "" };
};

const storedUser = loadUserFromStorage();

const initialState: MainState = {
  /* User */
  userName: storedUser.userName || "",
  userEmail: storedUser.userEmail || "",

  /* Field focus with ctrl+k (to register only once) */
  isFieldFocusRegistered: false,
};

export const mainSlice = createSlice({
  name: "main",
  initialState,
  reducers: {
    setUser: (state, action: PayloadAction<UserPayloadObject>) => {
      state.userName = action.payload.name;
      state.userEmail = action.payload.email;

      // Persist to localStorage for immediate availability on page load
      if (typeof window !== 'undefined') {
        localStorage.setItem('userData', JSON.stringify({
          userName: action.payload.name,
          userEmail: action.payload.email
        }));
      }
    },
    clearUser: (state) => {
      state.userName = "";
      state.userEmail = "";

      // Clear from localStorage on logout
      if (typeof window !== 'undefined') {
        localStorage.removeItem('userData');
      }
    },
  },
});

// Action creators are generated for each case reducer function
export const { setUser, clearUser } = mainSlice.actions;

export default mainSlice.reducer;
