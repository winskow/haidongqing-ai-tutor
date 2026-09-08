import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Redirect, router, useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import type { AccountOverview, LearningDashboard } from '@/types';
import { colors, radius } from '@/theme';

const greeting = () => {
  const hour = new Date().getHours();
  return hour < 12 ? '早上好' : hour < 18 ? '下午好' : '晚上好';
};

export default function HomeScreen() {
  const { user, token, profile, legalConsent, loading, isDemoMode } = useAuth();
  const [dashboard, setDashboard] = useState<LearningDashboard>();
  const [account, setAccount] = useState<AccountOverview>();

  useFocusEffect(useCallback(() => {
    if (!token) return;
    void Promise.all([api.getDashboard(token), api.getAccount(token)])
      .then(([nextDashboard, nextAccount]) => { setDashboard(nextDashboard); setAccount(nextAccount); })
      .catch(() => undefined);
  }, [token]));

  if (!loading && user && (!legalConsent?.accepted || legalConsent.requiresRenewal)) return <Redirect href="/legal-consent" />;
  if (!loading && (!user || !profile)) return <Redirect href={user ? '/onboarding' : '/'} />;
  const tasks = dashboard?.todayTasks || [];
  const completed = tasks.filter((task) => task.status === 'completed').length;
  const biggestGap = dashboard?.gaps.find((gap) => gap.gap != null);

  return <Screen>
    <View style={styles.top}>
      <View><Text style={styles.greeting}>{greeting()}，{profile?.nickname}。</Text><Text style={styles.sub}>今天我们继续向目标前进。</Text></View>
      <Pressable accessibilityLabel="账号与双端同步" onPress={() => router.push('/account')} style={styles.avatar}><Text style={styles.avatarText}>{profile?.nickname?.slice(0, 1)}</Text></Pressable>
    </View>
    <View style={styles.modeRow}>
      {isDemoMode && <Text style={styles.demo}>DEMO · 本地持久化</Text>}
      <Text style={styles.quota}>AI 今日剩余 {account?.entitlement.aiMessagesRemainingToday ?? '—'} 次</Text>
    </View>

    <View style={styles.goalCard}>
      <View><Text style={styles.goalKicker}>目标达成指数</Text><Text style={styles.goalIndex}>{Math.round(dashboard?.goalAchievementIndex || 0)}<Text style={styles.goalUnit}> / 100</Text></Text></View>
      <View style={styles.goalRight}><Text style={styles.goalName}>{dashboard?.goal?.targetUniversity || profile?.targetUniversity || '先设置目标大学'}</Text><Pressable onPress={() => router.push('/learning')}><Text style={styles.goalLink}>查看目标进度 →</Text></Pressable></View>
    </View>

    <Pressable style={styles.admissions} onPress={() => router.push('/admissions')}>
      <View style={styles.admissionsIcon}><Ionicons name="map-outline" size={22} color={colors.primary} /></View>
      <View style={styles.actionText}><Text style={styles.admissionsKicker}>V0.43 · 数据深度补全</Text><Text style={styles.admissionsTitle}>升学信息中心</Text><Text style={styles.muted}>全国31地区基础覆盖完成，浙江与山东已接入2026官方一分一段表</Text></View>
      <Ionicons name="chevron-forward" size={19} color={colors.primary} />
    </Pressable>

    <View style={styles.tutor}>
      <View style={styles.tutorIcon}><Ionicons name="sparkles" size={22} color={colors.accent} /></View>
      <Text style={styles.kicker}>你的专属升学学习教练</Text>
      <Text style={styles.tutorTitle}>{biggestGap ? `先缩小${biggestGap.subject}的差距` : '今天想从哪里开始？'}</Text>
      <Text style={styles.tutorCopy}>{biggestGap ? `当前距离学科目标约 ${biggestGap.gap} 个百分点。Tutor 已能读取你的真实成绩和任务。` : '录入成绩、设置目标后，我会从目标大学倒推今天的行动。'}</Text>
      <Button title="和我的 Tutor 聊聊" variant="secondary" onPress={() => router.push('/tutor')} />
    </View>

    <View style={styles.sectionHead}><Text style={styles.sectionTitle}>今日学习</Text><Pressable onPress={() => router.push('/learning')}><Text style={styles.link}>查看全部</Text></Pressable></View>
    <Pressable style={styles.card} onPress={() => router.push('/learning')}>
      <View><Text style={styles.cardTitle}>{tasks.length ? '今日计划' : '还没有今日计划'}</Text><Text style={styles.muted}>{tasks.length ? '完成一个小任务，就是向目标靠近一步' : '完成考试和目标设置后即可自动生成'}</Text></View>
      <View style={styles.metrics}><View><Text style={styles.metric}>{tasks.length}</Text><Text style={styles.metricLabel}>项任务</Text></View><View style={styles.line} /><View><Text style={styles.metric}>{completed}</Text><Text style={styles.metricLabel}>已完成</Text></View></View>
      <View style={styles.progress}><View style={[styles.progressFill, { width: `${tasks.length ? completed / tasks.length * 100 : 0}%` }]} /></View>
    </Pressable>

    <Text style={styles.sectionTitle}>开始构建目标闭环</Text>
    <View style={styles.actions}>
      <Action icon="document-text-outline" title="录入考试" caption={`${dashboard?.recentExams.length || 0}/3 次趋势基线`} onPress={() => router.push('/exam')} />
      <Action icon="flag-outline" title="设置目标" caption={dashboard?.goal ? '目标已建立' : '设置各科目标分'} onPress={() => router.push('/goal')} />
      <Action icon="analytics-outline" title="差距与计划" caption={biggestGap ? `${biggestGap.subject}优先` : '等待成绩数据'} onPress={() => router.push('/learning')} />
      <Action icon="school-outline" title="升学中心" caption="全国31个内地省区市 · 工具、志愿与资讯" onPress={() => router.push('/admissions')} />
    </View>

    <Text style={styles.sectionTitle}>我的学习状态</Text>
    <View style={styles.grid}>
      <Stat icon="school-outline" label="目标大学" value={dashboard?.goal?.targetUniversity || profile?.targetUniversity || '待设定'} />
      <Stat icon="trending-up-outline" label="最近成绩" value={dashboard?.recentExams[0] ? `${dashboard.recentExams[0].totalScore} 分` : '暂无记录'} />
      <Stat icon="checkmark-done-outline" label="本周完成率" value={`${Math.round(dashboard?.taskCompletionRate || 0)}%`} />
      <Stat icon="alert-circle-outline" label="最大差距" value={biggestGap ? `${biggestGap.subject} ${biggestGap.gap}` : '待分析'} />
    </View>
  </Screen>;
}

function Action({ icon, title, caption, onPress }: { icon: keyof typeof Ionicons.glyphMap; title: string; caption: string; onPress(): void }) {
  return <Pressable style={styles.action} onPress={onPress}><View style={styles.actionIcon}><Ionicons name={icon} size={20} color={colors.primary} /></View><View style={styles.actionText}><Text style={styles.actionTitle}>{title}</Text><Text style={styles.muted}>{caption}</Text></View><Ionicons name="chevron-forward" size={17} color={colors.textMuted} /></Pressable>;
}
function Stat({ icon, label, value }: { icon: keyof typeof Ionicons.glyphMap; label: string; value: string }) {
  return <View style={styles.stat}><Ionicons name={icon} size={19} color={colors.primary} /><Text style={styles.statLabel}>{label}</Text><Text style={styles.statValue} numberOfLines={1}>{value}</Text></View>;
}

const styles = StyleSheet.create({
  top: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 8, marginBottom: 8 }, greeting: { fontSize: 27, fontWeight: '800', color: colors.text }, sub: { color: colors.textMuted, marginTop: 8 },
  avatar: { width: 44, height: 44, borderRadius: 16, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' }, avatarText: { color: colors.primary, fontWeight: '800' },
  modeRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }, demo: { color: colors.textMuted, fontSize: 10, letterSpacing: 1.4 }, quota: { color: colors.primary, fontSize: 11, fontWeight: '700', backgroundColor: colors.primarySoft, paddingHorizontal: 10, paddingVertical: 5, borderRadius: radius.pill },
  goalCard: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 18, marginBottom: 12 }, goalKicker: { color: colors.textMuted, fontSize: 11 }, goalIndex: { color: colors.primary, fontSize: 34, fontWeight: '800', marginTop: 3 }, goalUnit: { color: colors.textMuted, fontSize: 12 }, goalRight: { alignItems: 'flex-end', maxWidth: '55%' }, goalName: { color: colors.text, fontWeight: '700', fontSize: 15 }, goalLink: { color: colors.primary, fontWeight: '700', fontSize: 11, marginTop: 8 },
  admissions: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#FFF5DD', borderRadius: radius.md, padding: 16, marginBottom: 14, borderWidth: 1, borderColor: '#EFDDAE' }, admissionsIcon: { width: 42, height: 42, borderRadius: 14, backgroundColor: colors.white, alignItems: 'center', justifyContent: 'center' }, admissionsKicker: { color: '#8B6720', fontSize: 10, letterSpacing: 1 }, admissionsTitle: { color: colors.text, fontWeight: '800', fontSize: 16, marginTop: 2 },
  tutor: { backgroundColor: colors.primary, borderRadius: radius.lg, padding: 24, marginBottom: 28 }, tutorIcon: { width: 42, height: 42, backgroundColor: '#295346', borderRadius: 15, alignItems: 'center', justifyContent: 'center', marginBottom: 18 }, kicker: { color: '#B8CEC4', fontSize: 12, letterSpacing: 1.2 }, tutorTitle: { color: colors.white, fontSize: 25, fontWeight: '800', marginTop: 8 }, tutorCopy: { color: '#C9D8D1', lineHeight: 22, marginVertical: 14 },
  sectionHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }, sectionTitle: { fontSize: 19, fontWeight: '800', color: colors.text, marginBottom: 13 }, link: { color: colors.primary, fontSize: 12, fontWeight: '700', marginBottom: 13 }, card: { padding: 20, borderRadius: radius.md, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, marginBottom: 28 }, cardTitle: { fontSize: 17, fontWeight: '700', color: colors.text }, muted: { color: colors.textMuted, fontSize: 12, marginTop: 4, lineHeight: 18 },
  metrics: { flexDirection: 'row', alignItems: 'center', gap: 22, marginTop: 20 }, metric: { fontSize: 26, color: colors.primary, fontWeight: '800' }, metricLabel: { color: colors.textMuted, fontSize: 12 }, line: { width: 1, height: 38, backgroundColor: colors.border }, progress: { height: 6, borderRadius: 4, backgroundColor: colors.surfaceMuted, marginTop: 18, overflow: 'hidden' }, progressFill: { height: 6, borderRadius: 4, backgroundColor: colors.accent },
  actions: { gap: 9, marginBottom: 28 }, action: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: colors.surface, padding: 14, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border }, actionIcon: { width: 38, height: 38, borderRadius: 13, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' }, actionText: { flex: 1 }, actionTitle: { color: colors.text, fontWeight: '700' },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12, paddingBottom: 12 }, stat: { width: '48%', minHeight: 112, borderRadius: radius.md, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, padding: 16 }, statLabel: { color: colors.textMuted, fontSize: 12, marginTop: 10 }, statValue: { color: colors.text, fontWeight: '700', marginTop: 5 },
});
