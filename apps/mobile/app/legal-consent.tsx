import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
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
  const [aiDataConsent, setAiDataConsent] = useState(Boolean(legalConsent?.aiDataConsent));
  const [accepted, setAccepted] = useState(Boolean(legalConsent?.accepted && !legalConsent.requiresRenewal));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    void api.getLegalPolicies().then(setPolicies).catch((reason) => {
      setError(reason instanceof Error ? reason.message : '协议加载失败');
    });
  }, []);

  const submit = async () => {
    if (!ageGroup) {
      setError('请先选择你的年龄范围。');
      return;
    }
    if (!accepted) {
      setError('请勾选“我已阅读并同意”后继续。');
      return;
    }
    if (ageGroup === 'minor_under_14' && !guardianConfirmed) {
      setError('未满14周岁用户必须由监护人阅读并确认后使用。');
      return;
    }
    setLoading(true); setError('');
    try {
      await acceptLegalPolicies(ageGroup, guardianConfirmed, ageGroup === 'minor_under_14' ? false : aiDataConsent);
      router.replace(profile ? '/home' : '/onboarding');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '同意记录保存失败');
    } finally { setLoading(false); }
  };

  const selectAge = (label: string) => {
    setAgeGroup((Object.keys(ageLabels) as AgeGroup[]).find((key) => ageLabels[key] === label));
    setGuardianConfirmed(false);
    setAiDataConsent(false);
    setError('');
  };

  return <Screen>
    <Text style={styles.title}>协议与隐私</Text>
    <Text style={styles.copy}>请了解信息如何使用，并根据真实年龄完成确认。协议更新后，我们会再次征求你的同意。</Text>
    {policies && !policies.productionReady ? <View style={styles.warning}><Text style={styles.warningTitle}>开发环境提示</Text><Text style={styles.warningCopy}>正式运营主体和隐私邮箱尚未配置，本版本不能直接提交商店审核。</Text></View> : null}

    {(policies?.documents || []).map((document) => <View style={styles.document} key={document.key}>
      <Text style={styles.documentTitle}>{document.title}</Text>
      <Text style={styles.version}>版本 {document.version} · 生效日期 {document.effectiveDate}</Text>
      {document.sections.map((section) => <View key={section.heading} style={styles.section}>
        <Text style={styles.sectionTitle}>{section.heading}</Text>
        <Text style={styles.sectionBody}>{section.body}</Text>
      </View>)}
    </View>)}

    {token ? <View style={styles.confirmation}>
      <Text style={styles.confirmationTitle}>确认后开始使用</Text>
      <Text style={styles.confirmationCopy}>请选择真实年龄范围，并确认已经阅读上述全部内容。</Text>
      <Text style={styles.label}>你的年龄范围（必选）</Text>
      <ChoiceChips values={Object.values(ageLabels)} selected={ageGroup ? ageLabels[ageGroup] : undefined} onChange={selectAge} />
      {ageGroup === 'minor_under_14' ? <Pressable
        accessibilityRole="checkbox"
        accessibilityState={{ checked: guardianConfirmed }}
        style={styles.checkRow}
        onPress={() => { setGuardianConfirmed((value) => !value); setError(''); }}
      >
        <View style={[styles.checkbox, guardianConfirmed && styles.checked]}><Text style={styles.checkmark}>{guardianConfirmed ? '✓' : ''}</Text></View>
        <Text style={styles.checkText}>我是该用户的监护人，已经阅读并同意未成年人个人信息保护规则。</Text>
      </Pressable> : null}
      <Pressable
        accessibilityRole="checkbox"
        accessibilityState={{ checked: accepted }}
        style={styles.checkRow}
        onPress={() => { setAccepted((value) => !value); setError(''); }}
      >
        <View style={[styles.checkbox, accepted && styles.checked]}><Text style={styles.checkmark}>{accepted ? '✓' : ''}</Text></View>
        <Text style={styles.checkText}>我已阅读并同意用户服务协议、隐私政策、未成年人保护规则和 AI 使用说明。</Text>
      </Pressable>
      {ageGroup === 'minor_under_14' ? <View style={styles.aiNotice}>
        <Text style={styles.aiNoticeTitle}>AI Tutor 暂不开放</Text>
        <Text style={styles.aiNoticeText}>首发版本不向未满14周岁用户发送数据到第三方 AI；成绩、目标、任务和升学资料功能仍可正常使用。</Text>
      </View> : <Pressable
        accessibilityRole="checkbox"
        accessibilityState={{ checked: aiDataConsent }}
        style={styles.checkRow}
        onPress={() => { setAiDataConsent((value) => !value); setError(''); }}
      >
        <View style={[styles.checkbox, aiDataConsent && styles.checked]}><Text style={styles.checkmark}>{aiDataConsent ? '✓' : ''}</Text></View>
        <Text style={styles.checkText}>我单独同意将本次问题和生成回答所必需的去标识化学习信息发送给 {policies?.aiProviderName || '已披露的 AI 服务商'}。不同意仍可使用非 AI 功能。</Text>
      </Pressable>}
      {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
      <Button title="同意并继续" loading={loading} disabled={!policies} onPress={() => void submit()} accessibilityRole="button" />
      {(!legalConsent?.accepted || legalConsent.requiresRenewal) ? <Button title="不同意并退出登录" variant="ghost" onPress={() => void signOut().then(() => router.replace('/'))} accessibilityRole="button" /> : null}
    </View> : <Button title="阅读完毕，返回" onPress={() => router.back()} accessibilityRole="button" />}
  </Screen>;
}

const styles = StyleSheet.create({
  title: { color: colors.text, fontSize: 29, fontWeight: '800', marginTop: 8 },
  copy: { color: colors.textMuted, lineHeight: 22, marginTop: 10, marginBottom: 20 },
  warning: { backgroundColor: '#FFF5DD', borderColor: '#EFDDAE', borderWidth: 1, borderRadius: radius.md, padding: 16, marginBottom: 22 },
  warningTitle: { color: '#8B6720', fontWeight: '800' }, warningCopy: { color: '#765D2A', fontSize: 12, lineHeight: 19, marginTop: 5 },
  label: { color: colors.text, fontWeight: '700', marginTop: 18, marginBottom: 10 },
  document: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: radius.md, padding: 18, marginTop: 18 },
  documentTitle: { color: colors.text, fontSize: 18, fontWeight: '800' }, version: { color: colors.textMuted, fontSize: 11, marginTop: 5, marginBottom: 12 },
  section: { marginTop: 10 }, sectionTitle: { color: colors.primary, fontWeight: '700', fontSize: 13 }, sectionBody: { color: colors.textMuted, fontSize: 12, lineHeight: 19, marginTop: 4 },
  checkRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 11, marginTop: 18 }, checkbox: { width: 23, height: 23, borderWidth: 1, borderColor: colors.border, borderRadius: 6, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' }, checked: { backgroundColor: colors.primary, borderColor: colors.primary }, checkmark: { color: colors.white, fontWeight: '800' }, checkText: { flex: 1, color: colors.text, fontSize: 13, lineHeight: 20 },
  error: { color: colors.danger, marginVertical: 12 },
  confirmation: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: radius.md, padding: 18, marginTop: 22, gap: 8 },
  confirmationTitle: { color: colors.text, fontSize: 18, fontWeight: '800' },
  confirmationCopy: { color: colors.textMuted, fontSize: 13, lineHeight: 20 },
  aiNotice: { backgroundColor: colors.primarySoft, borderRadius: radius.md, padding: 14, marginTop: 14 },
  aiNoticeTitle: { color: colors.primary, fontWeight: '800', fontSize: 13 },
  aiNoticeText: { color: colors.textMuted, fontSize: 12, lineHeight: 19, marginTop: 5 },
});
