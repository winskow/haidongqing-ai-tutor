import { createContext, useCallback, useContext, useEffect, useState, type PropsWithChildren } from 'react';
import { router } from 'expo-router';
import { isSupabaseConfigured, supabase } from '@/lib/supabase';
import { storage } from '@/lib/storage';
import { api, setUnauthorizedHandler } from '@/lib/api';
import type { AgeGroup, AuthUser, LegalConsentStatus, StudentProfile } from '@/types';

interface AuthValue {
  user: AuthUser | null;
  token: string | null;
  profile: StudentProfile | null;
  legalConsent: LegalConsentStatus | null;
  loading: boolean;
  isDemoMode: boolean;
  signIn(email: string, password: string): Promise<void>;
  signUp(email: string, password: string): Promise<void>;
  signOut(): Promise<void>;
  deleteAccount(): Promise<void>;
  acceptLegalPolicies(ageGroup: AgeGroup, guardianConfirmed: boolean, aiDataConsent: boolean): Promise<void>;
  saveProfile(profile: StudentProfile): Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

const demoId = (email: string) => {
  let hash = 0;
  for (const char of email.toLowerCase()) hash = ((hash << 5) - hash + char.charCodeAt(0)) | 0;
  return `demo-${Math.abs(hash)}`;
};

export function AuthProvider({ children }: PropsWithChildren) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [legalConsent, setLegalConsent] = useState<LegalConsentStatus | null>(null);
  const [loading, setLoading] = useState(true);

  const applySession = useCallback(async (nextUser: AuthUser | null, nextToken: string | null) => {
    setLoading(true);
    try {
      setUser(nextUser); setToken(nextToken); setLegalConsent(null);
      if (!nextUser) { setProfile(null); return; }
      let stored = await storage.getProfile(nextUser.id);
      if (!stored && nextToken && isSupabaseConfigured) {
        try {
          stored = await api.getProfile(nextToken);
          await storage.setProfile(nextUser.id, stored);
        } catch { /* A missing remote profile correctly continues to onboarding. */ }
      }
      setProfile(stored);
      if (nextToken) {
        try { setLegalConsent(await api.getLegalConsent(nextToken)); }
        catch { setLegalConsent(null); }
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(async () => {
      try {
        if (supabase) await supabase.auth.signOut({ scope: 'local' });
        else await storage.setSession(null);
      } finally {
        await applySession(null, null);
        router.replace('/');
      }
    });
    return () => setUnauthorizedHandler(null);
  }, [applySession]);

  useEffect(() => {
    void (async () => {
      try {
        if (supabase) {
          const { data } = await supabase.auth.getSession();
          const session = data.session;
          await applySession(session?.user ? { id: session.user.id, email: session.user.email || '' } : null, session?.access_token || null);
        } else {
          const session = await storage.getSession();
          await applySession(session?.user || null, session?.accessToken || null);
        }
      } finally { setLoading(false); }
    })();
    if (!supabase) return;
    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      void applySession(session?.user ? { id: session.user.id, email: session.user.email || '' } : null, session?.access_token || null);
    });
    return () => data.subscription.unsubscribe();
  }, [applySession]);

  const demoAuth = async (email: string) => {
    const demoUser = { id: demoId(email), email };
    const accessToken = `demo:${demoUser.id}`;
    await storage.setSession({ user: demoUser, accessToken });
    await applySession(demoUser, accessToken);
  };

  const signIn = async (email: string, password: string) => {
    if (!supabase) return demoAuth(email);
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw new Error(error.message);
  };
  const signUp = async (email: string, password: string) => {
    if (!supabase) return demoAuth(email);
    const { data, error } = await supabase.auth.signUp({ email, password });
    if (error) throw new Error(error.message);
    if (!data.session) throw new Error('注册成功，请先在邮箱中完成验证后登录。');
  };
  const signOut = async () => {
    if (supabase) await supabase.auth.signOut();
    else await storage.setSession(null);
    await applySession(null, null);
  };
  const deleteAccount = async () => {
    if (!user || !token) throw new Error('登录已失效，请重新登录。');
    const deletedUserId = user.id;
    await api.deleteAccount(token);
    if (supabase) await supabase.auth.signOut({ scope: 'local' });
    else await storage.setSession(null);
    await storage.removeProfile(deletedUserId);
    await applySession(null, null);
  };
  const acceptLegalPolicies = async (ageGroup: AgeGroup, guardianConfirmed: boolean, aiDataConsent: boolean) => {
    if (!token) throw new Error('登录已失效，请重新登录。');
    const policies = await api.getLegalPolicies();
    const policyVersion = policies.documents[0]?.version;
    if (!policyVersion) throw new Error('暂时无法读取协议版本，请稍后重试。');
    setLegalConsent(await api.saveLegalConsent(token, policyVersion, ageGroup, guardianConfirmed, aiDataConsent));
  };
  const saveProfile = async (nextProfile: StudentProfile) => {
    if (!user || !token) throw new Error('登录已失效，请重新登录。');
    await api.saveProfile(token, nextProfile);
    await storage.setProfile(user.id, nextProfile);
    setProfile(nextProfile);
  };

  const value: AuthValue = { user, token, profile, legalConsent, loading, isDemoMode: !isSupabaseConfigured, signIn, signUp, signOut, deleteAccount, acceptLegalPolicies, saveProfile };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used within AuthProvider');
  return value;
}
