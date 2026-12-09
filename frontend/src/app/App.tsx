import { MotionConfig } from "motion/react";
import { RouterProvider } from "react-router-dom";
import { AppProviders } from "./AppProviders";
import { router } from "./router";

export function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AppProviders>
        <RouterProvider router={router} />
      </AppProviders>
    </MotionConfig>
  );
}

export default App;
