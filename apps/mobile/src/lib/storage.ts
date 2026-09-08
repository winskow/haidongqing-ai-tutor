import AsyncStorage from '@react-native-async-storage/async-storage';
import type { AuthUser, StudentProfile } from '@/types';

const SESSION_KEY = 'hdq.session.v1';
const profileKey = (id: string) => `hdq.profile.v1.${id}`;

export interface LocalSession { user: AuthUser; accessToken: string }

export const storage = {
  getSession: async () => {
    const raw = await AsyncStorage.getItem(SESSION_KEY);
    return raw ? (JSON.parse(raw) as LocalSession) : null;
  },
  setSession: (session: LocalSession | null) =>
    session
      ? AsyncStorage.setItem(SESSION_KEY, JSON.stringify(session))
      : AsyncStorage.removeItem(SESSION_KEY),
  getProfile: async (userId: string) => {
    const raw = await AsyncStorage.getItem(profileKey(userId));
    return raw ? (JSON.parse(raw) as StudentProfile) : null;
  },
  setProfile: (userId: string, profile: StudentProfile) =>
    AsyncStorage.setItem(profileKey(userId), JSON.stringify(profile)),
  removeProfile: (userId: string) => AsyncStorage.removeItem(profileKey(userId)),
};
