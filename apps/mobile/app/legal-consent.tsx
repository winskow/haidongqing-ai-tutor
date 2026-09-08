import { useEffect, useState } from 'react';
import { Alert, Pressable, StyleSheet, Text, View } from 'react-native';
import { router } from 'expo-router';
import { Button } from '@/components/Button';
import { ChoiceChips } from '@/components/ChoiceChips';
import { Screen } from '@/components/Screen';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import type { AgeGroup, LegalPolicyBundle } from '@/types';
import { colors, radius } from '@/theme';

const ageLabels: Record<AgeGroup, string> = {
  adult: '已满18周岁',
  minor_14_plus: '14至17周岁',
  minor_under_14: '未满14周岁',
};

export default function LegalConsentScreen() {
  const { token, profile, legalConsent, acceptLegalPolicies, signOut } = useAuth();
  const [policies, setPolicies] = useState<LegalPolicyBundle | null>(null);
  const [ageGroup, setAgeGroup] = useState<AgeGroup | undefined>(legalConsent?.ageGroup);
  const [guardianConfirmed, setGuardianConfirmed] = useState(Boolean(legalConsent?.guardianConfirmed));
  const [accepted, setAccepted] = useState(Boolean(legalConsent?.accepted && !legalConsent.requiresRenewal));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    void api.getLegalPolicies().then(setPolicies).catch((reason) => {
      setError(reason instanceof Error ? reason.message : '协议加载失败');
    });
  }, []);

  const submit = async () => {
    if (!ageGroup) return Alert.alert('请选择年龄范围');
    if (!accepted) return Alert.alert('请阅读并同意全部协议');
    if (ageGroup === 'minor_under_14' && !guardianConfirmed) {
      return Alert.alert('需要监护人确认', '未满14周岁用户必须由监护人阅读并同意后使用。');
    }
    setLoading(true); setError('');
    try {
      await acceptLegalPolicies(ageGroup, guardianConfirmed);
      router.replace(profile ? '/home' : '/onboarding');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '同意记录保存失败');
    } finally { setLoading(false); }
  };

  const selectAge = (label: string) => {
    setAgeGroup((Object.keys(ageLabels) as AgeGroup[]).find((key) => ageLabels[key] === label));
    setGuardianConfirmed(false);
  };

  return <Screen>
    <Text style={styles.title}>协议与隐私</Text>
    <Text style={styles.copy}>请了解信息如何使用，并根据真实年龄完成确认。协议更新后，我们会再次征求你的同意。</Text>
    {policies && !policies.productionReady ? <View style={styles.warning}><Text style={styles.warningTitle}>开发环境提示</Text><Text style={styles.warningCopy}>正式运营主体和隐私邮箱尚未配置，本版本不能直接提交商店审核。</Text></View> : null}

    {token ? <><Text style={styles.label}>你的年龄范围</Text>
    <ChoiceChips values={Object.values(ageLabels)} selected={ageGroup ? ageLabels[ageGroup] : undefined} onChange={selectAge} /></> : null}

    {(policies?.documents || []).map((document) => <View style={styles.document} key={document.key}>
      <Text style={styles.documentTitle}>{document.title}</Text>
      <Text style={styles.version}>版本 {document.version} · 生效日期 {document.effectiveDate}</Text>
      {document.sections.map((section) => <View key={section.heading} style={styles.section}>
        <Text style={styles.sectionTitle}>{section.heading}</Text>
        <Text style={styles.sectionBody}>{section.body}</Text>
      </View>)}
    </View>)}

    {token && ageGroup === 'minor_under_14' ? <Pressable style={styles.checkRow} onPress={() => setGuardianConfirmed((value) => !value)}>
      <View style={[styles.checkbox, guardianConfirmed && styles.checked]}><Text style={styles.checkmark}>{guardianConfirmed ? '✓' : ''}</Text></View>
      <Text style={styles.checkText}>我是该用户的监护人，已经阅读并同意未成年人个人信息保护规则。</Text>
    </Pressable> : null}
    {token ? <Pressable style={styles.checkRow} onPress={() => setAccepted((value) => !value)}>
      <View style={[styles.checkbox, accepted && styles.checked]}><Text style={styles.checkmark}>{accepted ? '✓' : ''}</Text></View>
      <Text style={styles.checkText}>我已阅读并同意用户服务协议、隐私政策、未成年人保护规则和 AI 使用说明。</Text>
    </Pressable> : null}
    {error ? <Text style={styles.error}>{error}</Text> : null}
    {token ? <Button title="同意并继续" loading={loading} disabled={!policies} onPress={() => void submit()} /> : <Button title="阅读完毕，返回" onPress={() => router.back()} />}
    {token && (!legalConsent?.accepted || legalConsent.requiresRenewal) ? <Button title="不同意并退出登录" variant="ghost" onPress={() => void signOut().then(() => router.replace('/'))} /> : null}
  </Screen>;
}

const styles = StyleSheet.create({
  title: { color: colors.text, fontSize: 29, fontWeight: '800', marginTop: 8 },
  copy: { color: colors.textMuted, lineHeight: 22, marginTop: 10, marginBottom: 20 },
  warning: { backgroundColor: '#FFF5DD', borderColor: '#EFDDAE', borderWidth: 1, borderRadius: radius.md, padding: 16, marginBottom: 22 },
  warningTitle: { color: '#8B6720', fontWeight: '800' }, warningCopy: { color: '#765D2A', fontSize: 12, lineHeight: 19, marginTop: 5 },
  label: { color: colors.text, fontWeight: '700', marginBottom: 10 },
  document: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: radius.md, padding: 18, marginTop: 18 },
  documentTitle: { color: colors.text, fontSize: 18, fontWeight: '800' }, version: { color: colors.textMuted, fontSize: 11, marginTop: 5, marginBottom: 12 },
  section: { marginTop: 10 }, sectionTitle: { color: colors.primary, fontWeight: '700', fontSize: 13 }, sectionBody: { color: colors.textMuted, fontSize: 12, lineHeight: 19, marginTop: 4 },
  checkRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 11, marginTop: 18 }, checkbox: { width: 23, height: 23, borderWidth: 1, borderColor: colors.border, borderRadius: 6, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' }, checked: { backgroundColor: colors.primary, borderColor: colors.primary }, checkmark: { color: colors.white, fontWeight: '800' }, checkText: { flex: 1, color: colors.text, fontSize: 13, lineHeight: 20 },
  error: { color: colors.danger, marginVertical: 12 },
});
