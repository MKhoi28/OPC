// The message guard of the Android app (src-tauri/android/MessagePage.kt). It works without this page.
import type { MessageResult } from "../shared/types";

export interface GuardState {
  enabled: boolean; // the subscriber's consent
  canRead: boolean; // Android lets TraceOn read notifications
  running: boolean; // Android has started the guard; some phones block that
  canWarn: boolean; // Android lets TraceOn show a warning
  mayBeRestricted: boolean; // Android 13 and later block canRead for an app from an APK file
}
export interface Chat {
  id: number;
  app: string; // "SMS", "Zalo", "Messenger"
  name: string;
  at: number; // unix seconds, of the last message
  last: string;
  result: MessageResult | null;
}
export interface Message {
  text: string;
  at: number;
}

interface PhoneMessages {
  state(): string;
  setEnabled(on: boolean): void;
  restart(): void;
  askToRead(): void;
  askToWarn(): void;
  openAppInfo(): void;
  chats(): string;
  messages(id: number): string;
  clear(): void;
  takeOpened(): number;
}
/** Missing in browsers and on the iPhone: no other app's messages can be read there. */
export const guard = (window as { TraceOnMessages?: PhoneMessages }).TraceOnMessages;

export const guardState = (): GuardState => JSON.parse(guard!.state());
export const listChats = (): Chat[] => JSON.parse(guard!.chats());
export const listMessages = (id: number): Message[] => JSON.parse(guard!.messages(id));

/** Calls [open] with the chat of every warning the subscriber taps, also the one that started the app. */
export function onWarningTapped(open: (id: number) => void) {
  const take = () => {
    const id = guard?.takeOpened() ?? -1;
    if (id >= 0) open(id);
  };
  (window as { traceonOpenChat?: () => void }).traceonOpenChat = take;
  take();
}
