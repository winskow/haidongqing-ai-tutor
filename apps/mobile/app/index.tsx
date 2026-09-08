import { useEffect } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { useAuth } from '@/context/AuthContext';
import { colors } from '@/theme';

export default function WelcomeScreen() {
  const { user, profile, legalConsent, loading } = useAuth();
  useEffect(() => {
    if (!loading && user) router.replace(!legalConsent?.accepted || legalConsent.requiresRenewal ? '/legal-consent' : profile ? '/home' : '/onboarding');
  }, [loading, user, profile, legalConsent]);

  if (loading || user) return <View style={styles.loading}><ActivityIndicator color={colors.primary} /></View>;
  return (
    <Screen style={styles.content}>
      <View style={styles.brand}><View style={styles.mark}><Ionicons name="sparkles" size={29} color={colors.accent} /></View><Text style={styles.eyebrow}>HAIDONGQING</Text></View>
      <View style={styles.hero}><Text style={styles.title}>海冬青{`\n`}AI Tutor</Text><Text style={styles.subtitle}>每个学生，都应该拥有自己的 AI Tutor</Text></View>
      <View style={styles.footer}><Button title="开始使用" onPress={() => router.push('/auth')} /><Text style={styles.note}>为你的目标，建立一条清晰的学习路径</Text></View>
    </Screen>
  );
}
const styles = StyleSheet.create({ loading: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.background }, content: { justifyContent: 'space-between' }, brand: { flexDirection: 'row', alignItems: 'center', gap: 12 }, mark: { width: 50, height: 50, borderRadius: 18, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' }, eyebrow: { letterSpacing: 3, color: colors.textMuted, fontSize: 11, fontWeight: '700' }, hero: { marginTop: 60 }, title: { fontSize: 56, lineHeight: 62, letterSpacing: -2, fontWeight: '800', color: colors.primary }, subtitle: { marginTop: 24, color: colors.textMuted, fontSize: 19, lineHeight: 30, maxWidth: 310 }, footer: { gap: 16 }, note: { textAlign: 'center', color: colors.textMuted, fontSize: 12 } });
