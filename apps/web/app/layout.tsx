import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@fontsource-variable/noto-sans-devanagari";
import "./globals.css";
import { AppProviders } from "./providers";

export const metadata: Metadata = {
  title: "सफाई साथी",
  description: "लखनऊ में घरों से कूड़ा न उठने की शिकायतों के लिए।",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="hi">
      <body>
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
