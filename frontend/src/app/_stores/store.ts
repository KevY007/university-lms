import { configureStore } from "@reduxjs/toolkit";
import mainReducer from "./mainSlice";

export const store = configureStore({
  reducer: {
    main: mainReducer,
  },
});

// Infer the `RootState` and `AppDispatch` types from the store itself
export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;
