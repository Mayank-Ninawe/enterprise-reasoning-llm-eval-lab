import { MotionConfig } from "motion/react";
import { RouterProvider } from "react-router-dom";
import { AuthProvider } from "../auth/AuthContext";
import { AppProviders } from "./AppProviders";
import { router } from "./router";

export function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AuthProvider>
        <AppProviders>
          <RouterProvider router={router} />
        </AppProviders>
      </AuthProvider>
    </MotionConfig>
  );
}

export default App;
