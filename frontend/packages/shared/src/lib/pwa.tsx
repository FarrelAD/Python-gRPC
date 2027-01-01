import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { registerSW } from "virtual:pwa-register";

import { Button } from "../components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../components/ui/dialog";

export interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

interface PwaContextValue {
  canInstall: boolean;
  isInstalled: boolean;
  swStatus: string;
  promptInstall: () => Promise<void>;
}

const PwaContext = createContext<PwaContextValue | null>(null);

export function PwaProvider({ children }: { children: ReactNode }) {
  const [deferredPrompt, setDeferredPrompt] =
    useState<BeforeInstallPromptEvent | null>(null);
  const [isInstalled, setIsInstalled] = useState(false);
  const [swStatus, setSwStatus] = useState("checking...");
  const [helpOpen, setHelpOpen] = useState(false);

  useEffect(() => {
    const standalone =
      window.matchMedia("(display-mode: standalone)").matches ||
      (window.navigator as Navigator & { standalone?: boolean }).standalone ===
        true;
    setIsInstalled(standalone);

    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
    };
    const onAppInstalled = () => {
      setDeferredPrompt(null);
      setIsInstalled(true);
    };

    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    window.addEventListener("appinstalled", onAppInstalled);

    if ("serviceWorker" in navigator) {
      const updateSW = registerSW({
        immediate: true,
        onRegisteredSW(_swUrl, reg) {
          if (reg?.active) {
            setSwStatus("active");
          } else if (reg?.installing) {
            setSwStatus("installing");
          } else {
            setSwStatus("registered");
          }
        },
        onRegisterError() {
          setSwStatus("registration failed");
        },
      });
      void updateSW;
    } else {
      setSwStatus("unsupported");
    }

    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstall);
      window.removeEventListener("appinstalled", onAppInstalled);
    };
  }, []);

  const promptInstall = useCallback(async () => {
    if (deferredPrompt) {
      await deferredPrompt.prompt();
      const choice = await deferredPrompt.userChoice;
      if (choice.outcome === "accepted") {
        setDeferredPrompt(null);
      }
      return;
    }
    setHelpOpen(true);
  }, [deferredPrompt]);

  return (
    <PwaContext.Provider
      value={{
        canInstall: deferredPrompt !== null,
        isInstalled,
        swStatus,
        promptInstall,
      }}
    >
      {children}

      <Dialog open={helpOpen} onOpenChange={setHelpOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Install OyiVolt MBEM</DialogTitle>
            <DialogDescription>
              The browser&apos;s native install prompt is not currently active
              for this session. You can install the app manually:
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-2 text-sm text-muted-foreground">
            <p>
              <strong>Chrome / Edge (Desktop):</strong> Click the{" "}
              <em>Install</em> icon in the address bar, or open the browser menu
              (&vellip;) &rarr; <em>Save and share / Apps &rarr; Install</em>.
            </p>
            <p>
              <strong>Android (Chrome):</strong> Tap the browser menu (&vellip;)
              &rarr; <em>Add to Home screen</em> or <em>Install app</em>.
            </p>
            <p>
              <strong>iOS / iPadOS (Safari):</strong> Tap the <em>Share</em>{" "}
              button &rarr; <em>Add to Home Screen</em>.
            </p>
            <p className="text-xs">
              Note: Native PWA install requires serving over{" "}
              <code>https://</code> (or <code>localhost</code>) from a
              production build (<code>pnpm build</code>).
            </p>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setHelpOpen(false)}>
              Close
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </PwaContext.Provider>
  );
}

export function usePwa(): PwaContextValue {
  const ctx = useContext(PwaContext);
  if (!ctx) {
    throw new Error("usePwa must be used within PwaProvider");
  }
  return ctx;
}
