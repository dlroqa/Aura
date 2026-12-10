import type { CapacitorConfig } from '@capacitor/cli';

// NEVER change appId (Android applicationId; also the iOS bundle id set in the Xcode project):
// both platforms treat a different id as a different app, so updates would not keep user data.
// See docs/adr/0002-android-packaging.md and docs/adr/0006-ios-distribution-testflight.md.
const config: CapacitorConfig = {
  appId: 'io.github.dlroqa.aura',
  appName: 'Aura',
  webDir: 'dist',
  android: {
    path: '../mobile/android',
    // M0 debug feasibility build only: lets the https://localhost WebView reach a plain-HTTP Aura
    // server on the LAN. Must be removed before credentials cross this link (gate: M1).
    // See docs/adr/0003-m0-lan-http.md and docs/SECURITY.md.
    allowMixedContent: true,
  },
  ios: {
    path: '../mobile/ios',
  },
  experimental: {
    ios: {
      spm: {
        // The iOS project targets iOS 26.0 (App Intents `supportedModes`, ADR-0005), so `cap sync`
        // writes `.iOS(.v26)` into CapApp-SPM/Package.swift; that enum case needs tools 6.2+.
        swiftToolsVersion: '6.2',
      },
    },
  },
  server: {
    cleartext: true,
  },
};

export default config;
