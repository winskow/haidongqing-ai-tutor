import { useEffect, useState } from 'react';
import { Alert, Share, StyleSheet, Text, View } from 'react-native';
import { router } from 'expo-router';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import type { AccountLinkCode, AccountOverview, ContentReport, ContentReportReason, IdentityProvider } from '@/types';
import { colors, radius } from '@/theme';

const providerLabel: Record<IdentityProvider, string> = {
  demo: '本地演示账号',
  supabase: 'APP 邮箱账号',
  wechat_miniprogram: '微信小程序',
};
const reportReasonLabel: Record<ContentReportReason, string> = { inaccurate: '内容不准确', harmful: '有害或不当', privacy: '涉及隐私', other: '其他问题' };
const reportStatusLabel: Record<ContentReport['status'], string> = { pending: '等待审核', reviewed: '审核中', resolved: '已处理' };

export default function AccountScreen() {
  const { token, signOut, deleteAccount } = useAuth();
  const [account, setAccount] = useState<AccountOverview>();
  const [reports, setReports] = useState<ContentReport[]>([]);
  const [linkCode, setLinkCode] = useState<AccountLinkCode>();
  const [loading, setLoading] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!token) return;
    void Promise.all([api.getAccount(token), api.listTutorReports(token)])
      .then(([nextAccount, nextReports]) => { setAccount(nextAccount); setReports(nextReports); })
      .catch((reason) => setError(reason instanceof Error ? reason.message : '账号信息加载失败'));
  }, [token]);

  const generateCode = async () => {
    if (!token) return;
    setLoading(true); setError('');
    try { setLinkCode(await api.createAccountLinkCode(token)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : '绑定码生成失败'); }
    finally { setLoading(false); }
  };

  const logout = () => Alert.alert('退出登录', '确定要退出当前账号吗？', [
    { text: '取消', style: 'cancel' },
    { text: '退出', style: 'destructive', onPress: () => void signOut().then(() => router.replace('/')) },
  ]);

  const confirmDeletion = () => Alert.alert(
    '永久注销账号',
    '注销后，档案、考试、目标、任务、聊天、学习记忆、会员与双端关联都会永久删除，且无法恢复。',
    [
      { text: '取消', style: 'cancel' },
      {
        text: '永久注销', style: 'destructive', onPress: () => void (async () => {
          setDeleting(true); setError('');
          try {
            await deleteAccount();
            router.replace('/');
          } catch (reason) {
            setError(reason instanceof Error ? reason.message : '账号注销失败，请稍后重试');
          } finally { setDeleting(false); }
        })(),
      },
    ],
  );

  const exportData = async () => {
    if (!token) return;
    setExporting(true); setError('');
    try {
      const data = await api.exportAccount(token);
      await Share.share({
        title: '海冬青个人数据副本',
        message: JSON.stringify(data, null, 2),
      });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '个人数据导出失败，请稍后重试');
    } finally { setExporting(false); }
  };

  return <Screen>
    <Text style={styles.title}>一个账号，两端同步</Text>
    <Text style={styles.copy}>绑定后，APP 与微信小程序会共享考试、任务、聊天记录、学习记忆和会员权益。</Text>

    <View style={styles.pilotCard}>
      <Text style={styles.pilotKicker}>V0.44 · 官方投档历史补全</Text>
      <Text style={styles.pilotTitle}>体验志愿冲稳保推荐</Text>
      <Text style={styles.pilotCopy}>输入位次和选考科目，查看院校专业筛选流程。当前数据明确标注为功能演示。</Text>
      <Button title="进入全国31个内地省区市升学信息中心" variant="secondary" onPress={() => router.push('/admissions')} />
    </View>

    <Text style={styles.sectionTitle}>当前登录身份</Text>
    <View style={styles.card}>
      {(account?.identities || []).map((identity) => <View key={`${identity.provider}-${identity.email || ''}`} style={styles.identity}>
        <View style={styles.dot} />
        <View><Text style={styles.identityTitle}>{providerLabel[identity.provider]}</Text>{identity.email ? <Text style={styles.muted}>{identity.email}</Text> : null}</View>
      </View>)}
      {!account && !error ? <Text style={styles.muted}>正在读取账号…</Text> : null}
    </View>

    <Text style={styles.sectionTitle}>今日 AI 用量</Text>
    <View style={styles.usageCard}>
      <View style={styles.usageMetric}><Text style={styles.usageValue}>{account?.entitlement.aiMessagesUsedToday ?? '—'}</Text><Text style={styles.muted}>对话次数</Text></View>
      <View style={styles.usageMetric}><Text style={styles.usageValue}>{account ? account.entitlement.aiInputTokensToday.toLocaleString() : '—'}</Text><Text style={styles.muted}>输入 Token</Text></View>
      <View style={styles.usageMetric}><Text style={styles.usageValue}>{account ? account.entitlement.aiOutputTokensToday.toLocaleString() : '—'}</Text><Text style={styles.muted}>输出 Token</Text></View>
    </View>

    <Text style={styles.sectionTitle}>我的 AI 内容反馈</Text>
    <View style={styles.card}>
      {reports.length === 0 ? <Text style={styles.muted}>暂无举报记录。你可以在 Tutor 回答下方提交问题反馈。</Text> : reports.slice(0, 5).map((report) => <View key={report.id} style={styles.reportItem}>
        <View style={styles.reportHeader}><Text style={styles.reportReason}>{reportReasonLabel[report.reason]}</Text><Text style={[styles.reportStatus, report.status === 'resolved' && styles.reportResolved]}>{reportStatusLabel[report.status]}</Text></View>
        <Text style={styles.muted}>提交于 {new Date(report.createdAt).toLocaleString('zh-CN')}</Text>
        {report.resolutionMessage ? <Text style={styles.reportResolution}>{report.resolutionMessage}</Text> : null}
      </View>)}
    </View>

    <Text style={styles.sectionTitle}>关联微信小程序</Text>
    <View style={styles.linkCard}>
      <Text style={styles.linkTitle}>在小程序中输入一次性绑定码</Text>
      <Text style={styles.muted}>绑定码仅10分钟有效，只能使用一次。合并时以当前 APP 档案和目标为主，其他学习记录会安全合并。</Text>
      {linkCode ? <View style={styles.codeBox}>
        <Text selectable style={styles.code}>{linkCode.code}</Text>
        <Text style={styles.expiry}>请在 {new Date(linkCode.expiresAt).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })} 前使用</Text>
      </View> : null}
      <Button title={linkCode ? '重新生成绑定码' : '生成绑定码'} loading={loading} onPress={() => void generateCode()} />
    </View>

    {error ? <Text style={styles.error}>{error}</Text> : null}
    <Button title="更正学习档案" variant="secondary" onPress={() => router.push('/onboarding')} />
    <Button title="导出个人数据副本" loading={exporting} variant="secondary" onPress={() => void exportData()} />
    <Button title="查看协议与隐私设置" variant="secondary" onPress={() => router.push('/legal-consent')} />
    <Button title="退出当前账号" variant="ghost" onPress={logout} />
    <View style={styles.dangerZone}>
      <Text style={styles.dangerTitle}>注销账号</Text>
      <Text style={styles.muted}>申请会立即删除账号及全部个人学习数据。操作完成后无法恢复。</Text>
      <Button title="永久注销账号" loading={deleting} variant="danger" onPress={confirmDeletion} />
    </View>
  </Screen>;
}

const styles = StyleSheet.create({
  title: { color: colors.text, fontSize: 28, fontWeight: '800', marginTop: 8 },
  copy: { color: colors.textMuted, lineHeight: 22, marginTop: 10, marginBottom: 28 },
  pilotCard: { backgroundColor: colors.primary, borderRadius: radius.lg, padding: 20, marginBottom: 26, gap: 10 },
  pilotKicker: { color: '#B8CEC4', fontSize: 11, letterSpacing: 1.2 },
  pilotTitle: { color: colors.white, fontSize: 20, fontWeight: '800' },
  pilotCopy: { color: '#C9D8D1', fontSize: 13, lineHeight: 20 },
  sectionTitle: { color: colors.text, fontSize: 17, fontWeight: '800', marginBottom: 12 },
  card: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 18, marginBottom: 26, gap: 16 },
  usageCard: { flexDirection: 'row', backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, paddingVertical: 18, marginBottom: 26 },
  usageMetric: { flex: 1, alignItems: 'center', gap: 5 }, usageValue: { color: colors.primary, fontSize: 18, fontWeight: '800' },
  identity: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  dot: { width: 10, height: 10, borderRadius: 5, backgroundColor: colors.primary },
  identityTitle: { color: colors.text, fontWeight: '700' },
  reportItem: { gap: 7, paddingBottom: 14, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border },
  reportHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12 },
  reportReason: { color: colors.text, fontWeight: '700' },
  reportStatus: { color: '#8B6720', backgroundColor: '#FFF5DD', borderRadius: radius.pill, overflow: 'hidden', paddingHorizontal: 9, paddingVertical: 4, fontSize: 11, fontWeight: '700' },
  reportResolved: { color: colors.primary, backgroundColor: colors.primarySoft },
  reportResolution: { color: colors.primary, backgroundColor: colors.primarySoft, borderRadius: radius.sm, padding: 11, fontSize: 13, lineHeight: 20 },
  muted: { color: colors.textMuted, fontSize: 13, lineHeight: 20 },
  linkCard: { backgroundColor: colors.primarySoft, borderRadius: radius.lg, padding: 20, marginBottom: 14, gap: 14 },
  linkTitle: { color: colors.primary, fontSize: 18, fontWeight: '800' },
  codeBox: { backgroundColor: colors.surface, borderRadius: radius.md, padding: 18, alignItems: 'center' },
  code: { color: colors.primary, fontSize: 30, fontWeight: '800', letterSpacing: 3 },
  expiry: { color: colors.textMuted, fontSize: 12, marginTop: 8 },
  error: { color: colors.danger, marginVertical: 12 },
  dangerZone: { borderTopWidth: 1, borderTopColor: colors.border, marginTop: 18, paddingTop: 22, paddingBottom: 24, gap: 8 },
  dangerTitle: { color: colors.danger, fontSize: 16, fontWeight: '800' },
});
