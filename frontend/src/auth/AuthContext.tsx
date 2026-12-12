import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  onAuthStateChanged,
  signInWithEmailAndPassword,
  signOut as firebaseSignOut,
} from "firebase/auth";
import { DATA_MODE } from "../services/api/client";
import { firebaseAuth } from "../services/firebase";
import { AuthContext, type AuthContextValue } from "./context";

function getFriendlyAuthError(error: unknown): string {
  const code =
    typeof error === "object" && error !== null && "code" in error
      ? String(error.code)
      : "";

  if (
    code === "auth/invalid-credential" ||
    code === "auth/wrong-password" ||
    code === "auth/user-not-found"
  ) {
    return "Email ya password sahi nahi hai.";
  }
  if (code === "auth/too-many-requests") {
    return "Bahut attempts hue hain. Thodi der baad dobara try karo.";
  }
  if (code === "auth/network-request-failed") {
    return "Network issue hai. Internet connection check karo.";
  }
  if (code === "auth/user-disabled") {
    return "Ye account disabled hai. Workspace administrator se contact karo.";
  }

  return "Sign-in complete nahi ho saka. Details check karke dobara try karo.";
}

const missingConfigMessage =
  "Firebase frontend configuration missing hai. .env.local check karo.";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<import("firebase/auth").User | null>(null);
  const [loading, setLoading] = useState(
    DATA_MODE === "api" && firebaseAuth !== null,
  );
  const [authError, setAuthError] = useState<string | null>(
    DATA_MODE === "api" && !firebaseAuth ? missingConfigMessage : null,
  );

  useEffect(() => {
    if (DATA_MODE !== "api" || !firebaseAuth) return;

    return onAuthStateChanged(
      firebaseAuth,
      (nextUser) => {
        setUser(nextUser);
        setAuthError(null);
        setLoading(false);
      },
      () => {
        setUser(null);
        setAuthError(
          "Firebase session load nahi ho saka. Page refresh karke try karo.",
        );
        setLoading(false);
      },
    );
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    if (!firebaseAuth) {
      setAuthError(missingConfigMessage);
      throw new Error(missingConfigMessage);
    }

    setAuthError(null);

    try {
      await signInWithEmailAndPassword(firebaseAuth, email.trim(), password);
    } catch (error) {
      const message = getFriendlyAuthError(error);
      setAuthError(message);
      throw new Error(message, { cause: error });
    }
  }, []);

  const signOut = useCallback(async () => {
    if (!firebaseAuth) return;

    await firebaseSignOut(firebaseAuth);
    setUser(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, loading, authError, signIn, signOut }),
    [user, loading, authError, signIn, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
