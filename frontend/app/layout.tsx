import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VaultAgent · Secure Intelligence Console",
  description: "A guarded AI workspace for private knowledge, verified responses, and human-approved actions.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
