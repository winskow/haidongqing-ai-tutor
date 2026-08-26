import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, StyleSheet, Switch, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import type { MemoryOverview, MemoryType, StudentMemory } from '@/types';
import { colors, radius } from '@/theme';

const typeLabels: Record<MemoryType, string> = {
  learning_preference: '讲解偏好',
  learning_difficulty: '学习难点',
  study_habit: '学习习惯',
  motivation: '目标动力',
  commitment: '学习约定',
  other: '其他记忆',
};

export default function MemoryScreen() {
  const { token } = useAuth();
  const [overview, setOverview] = useState<MemoryOverview>();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string>();

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true); setError(undefined);
    try { setOverview(await api.getMemory(token)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : '学习记忆加载失败'); }
    finally { setLoading(false); }
  }, [token]);

  useEffect(() => { void load(); }, [load]);

  const toggle = async (enabled: boolean) => {
    if (!token || saving) return;
    setOverview((current) => current ? { ...current, enabled } : current); setSaving(true);
    try { setOverview(await api.setMemoryEnabled(token, enabled)); }
    catch (reason) { setOverview((current) => current ? { ...current, enabled: !enabled } : current); setError(reason instanceof Error ? reason.message : '设置失败'); }
    finally { setSaving(false); }
  };

  const remove = async (memory: StudentMemory) => {
    if (!token) return;
    try {
      await api.deleteMemory(token, memory.id);
      setOverview((current) => current ? { ...current, memories: current.memories.filter((item) => item.id !== memory.id) } : current);
    } catch (reason) { setError(reason instanceof Error ? reason.message : '删除失败'); }
  };

  const confirmClear = () => Alert.alert(
    '清除全部学习记忆？',
    '长期记忆和滚动摘要将被删除，原始聊天记录仍会保留。此操作无法撤销。',
    [
      { text: '取消', style: 'cancel' },
      { text: '全部清除', style: 'destructive', onPress: () => void clearAll() },
    ],
  );

  const clearAll = async () => {
    if (!token) return;
    try {
      await api.clearMemory(token);
      setOverview((current) => current ? { ...current, memories: [], conversationSummary: undefined } : current);
    } catch (reason) { setError(reason instanceof Error ? reason.message : '清除失败'); }
  };

  if (loading) return <Screen><View style={styles.center}><ActivityIndicator color={colors.primary} /><Text style={styles.muted}>正在读取学习记忆…</Text></View></Screen>;
  if (!overview) return <Screen><View style={styles.center}><Text style={styles.errorTitle}>暂时无法读取学习记忆</Text><Text style={styles.muted}>{error}</Text><Pressable onPress={() => void load()} style={styles.retry}><Text style={styles.retryText}>重新加载</Text></Pressable></View></Screen>;

  return <Screen>
    <View style={styles.hero}>
      <View style={styles.heroIcon}><Ionicons name="library-outline" size={23} color={colors.accent} /></View>
      <Text style={styles.title}>AI 记住了什么</Text>
      <Text style={styles.heroText}>Tutor 只读取滚动摘要和少量相关记忆，不会在每次回答时重复发送全部聊天历史。</Text>
    </View>

    <View style={styles.setting}>
      <View style={styles.settingCopy}><Text style={styles.settingTitle}>长期学习记忆</Text><Text style={styles.muted}>{overview.enabled ? '正在用于个性化辅导' : '已停止提取和读取长期记忆'}</Text></View>
      <Switch value={overview.enabled} disabled={saving} onValueChange={(value) => void toggle(value)} trackColor={{ false: '#C9D0CC', true: '#7FA795' }} thumbColor={colors.white} />
    </View>

    {error && <Text style={styles.error}>{error}</Text>}

    {overview.conversationSummary && <View style={styles.summary}>
      <Text style={styles.kicker}>对话滚动摘要</Text>
      <Text style={styles.summaryText}>{overview.conversationSummary}</Text>
    </View>}

    <View style={styles.sectionHead}><Text style={styles.sectionTitle}>长期记忆 · {overview.memories.length}</Text>{overview.memories.length > 0 && <Pressable onPress={confirmClear}><Text style={styles.clear}>全部清除</Text></Pressable>}</View>
    {overview.memories.length === 0 ? <View style={styles.empty}>
      <Ionicons name="leaf-outline" size={28} color={colors.primary} />
      <Text style={styles.emptyTitle}>还没有长期记忆</Text>
      <Text style={styles.emptyText}>你可以在 Tutor 中说“请记住，我更喜欢先看例题再练习”。随着使用，稳定的学习偏好、难点和习惯会沉淀在这里。</Text>
    </View> : <View style={styles.list}>{overview.memories.map((memory) => <View key={memory.id} style={styles.memory}>
      <View style={styles.memoryTop}><View style={styles.tags}><Text style={styles.typeTag}>{typeLabels[memory.memoryType]}</Text>{memory.subject && <Text style={styles.subjectTag}>{memory.subject}</Text>}</View><Pressable accessibilityLabel="删除这条记忆" hitSlop={10} onPress={() => void remove(memory)}><Ionicons name="trash-outline" size={18} color={colors.textMuted} /></Pressable></View>
      <Text style={styles.memoryText}>{memory.content}</Text>
      <Text style={styles.confidence}>可信度 {Math.round(memory.confidence * 100)}% · 重要度 {memory.importance}/5</Text>
    </View>)}</View>}
    <Text style={styles.privacy}>你可以随时删除或关闭记忆。系统应只记录学习辅导所需的客观信息，不使用人格或心理标签。</Text>
  </Screen>;
}

const styles = StyleSheet.create({
  center: { flex: 1, minHeight: 420, alignItems: 'center', justifyContent: 'center', gap: 12 },
  hero: { backgroundColor: colors.primary, borderRadius: radius.lg, padding: 23, marginBottom: 16 },
  heroIcon: { width: 43, height: 43, borderRadius: 15, backgroundColor: '#295346', alignItems: 'center', justifyContent: 'center', marginBottom: 15 },
  title: { color: colors.white, fontSize: 24, fontWeight: '800' },
  heroText: { color: '#C9D8D1', lineHeight: 21, marginTop: 9 },
  setting: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 17, marginBottom: 14 },
  settingCopy: { flex: 1, paddingRight: 12 }, settingTitle: { color: colors.text, fontWeight: '800', fontSize: 16 }, muted: { color: colors.textMuted, fontSize: 12, lineHeight: 19, marginTop: 4, textAlign: 'center' },
  error: { color: colors.danger, marginBottom: 12 }, errorTitle: { color: colors.text, fontSize: 19, fontWeight: '800' }, retry: { padding: 12 }, retryText: { color: colors.primary, fontWeight: '700' },
  summary: { backgroundColor: colors.primarySoft, borderRadius: radius.md, padding: 17, marginBottom: 24 }, kicker: { color: colors.primary, fontSize: 11, fontWeight: '800', letterSpacing: 1 }, summaryText: { color: colors.text, lineHeight: 21, marginTop: 8 },
  sectionHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }, sectionTitle: { color: colors.text, fontSize: 18, fontWeight: '800' }, clear: { color: colors.danger, fontSize: 12, fontWeight: '700' },
  empty: { alignItems: 'center', padding: 28, borderRadius: radius.md, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border }, emptyTitle: { color: colors.text, fontWeight: '800', fontSize: 17, marginTop: 11 }, emptyText: { color: colors.textMuted, textAlign: 'center', lineHeight: 21, marginTop: 8 },
  list: { gap: 10 }, memory: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 16 }, memoryTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }, tags: { flexDirection: 'row', gap: 7 }, typeTag: { color: colors.primary, backgroundColor: colors.primarySoft, borderRadius: radius.pill, paddingHorizontal: 9, paddingVertical: 4, fontSize: 11, fontWeight: '700' }, subjectTag: { color: '#7A5A1D', backgroundColor: '#F7EBCF', borderRadius: radius.pill, paddingHorizontal: 9, paddingVertical: 4, fontSize: 11 }, memoryText: { color: colors.text, lineHeight: 22, fontSize: 15, marginTop: 12 }, confidence: { color: colors.textMuted, fontSize: 10, marginTop: 10 },
  privacy: { color: colors.textMuted, fontSize: 11, lineHeight: 18, textAlign: 'center', marginVertical: 22 },
});
