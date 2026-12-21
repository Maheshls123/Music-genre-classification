import type { Metadata } from "next";
import "./globals.css";
import { ThemeProvider } from "@/context/ThemeContext";
import { AuthProvider } from "@/context/AuthContext";
import { PlayerProvider } from "@/context/PlayerContext";
import { ApplicationShell } from "@/components/ApplicationShell";

export const metadata: Metadata = {
  title: "SonicPulse — Music Streaming Studio",
  description:
    "Responsive music streaming platform with authorized full-track playback, playlists, library management, and AcousticAI integration.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body>
        <ThemeProvider>
          <AuthProvider>
            <PlayerProvider>
              <ApplicationShell>{children}</ApplicationShell>
            </PlayerProvider>
          </AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
