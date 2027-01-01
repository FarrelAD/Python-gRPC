import { Toaster as Sonner, toast } from "sonner";

import { useTheme } from "../../lib/theme";

export { toast };

export function Toaster() {
  const { theme } = useTheme();
  return <Sonner theme={theme} richColors position="bottom-right" />;
}
