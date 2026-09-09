import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, FlatList, KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import type { ContentReportReason, TutorAvailability, TutorMessage } from '@/types';
import { colors, radius } from '@/theme';

const starter = '我今天应该先学什么？';
export default function TutorScreen() {
  const router = useRouter();
  const { token, profile } = useAuth();
  const [messages, setMessages] = useState<TutorMessage[]>([]);
  const [conversationId, setConversationId] = useState<string>();
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string>();
  const [failedMessage, setFailedMessage] = useState<string>();
  const [availability, setAvailability] = useState<TutorAvailability>();
  const listRef = useRef<FlatList<TutorMessage>>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true); setError(undefined);
    try {
      const status = await api.getTutorStatus(token);
      setAvailability(status);
      if (!status.available) return;
      const conversation = await api.getConversation(token);
      setConversationId(conversation.id); setMessages(conversation.messages);
    } catch (reason) { setError(reason instanceof Error ? reason.message : '加载对话失败'); }
    finally { setLoading(false); }
  }, [token]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => { if (messages.length) requestAnimationFrame(() => listRef.current?.scrollToEnd({ animated: true })); }, [messages, sending]);

  const send = async (value = input) => {
    const text = value.trim();
    if (!text || !token || sending || !availability?.available) return;
    const optimistic: TutorMessage = { id: `local-${Date.now()}`, role: 'user', content: text, createdAt: new Date().toISOString(), aiGenerated: false };
    setMessages((current) => [...current, optimistic]); setInput(''); setSending(true); setError(undefined); setFailedMessage(undefined);
    try {
      if (profile) await api.saveProfile(token, profile);
      const result = await api.chat(token, text, conversationId);
      setConversationId(result.conversationId); setMessages((current) => [...current, result.message]);
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Tutor 暂时无法回答'); setFailedMessage(text); }
    finally { setSending(false); }
  };

  const retry = () => {
    if (!failedMessage) return;
    const text = failedMessage;
    setMessages((current) => {
      const index = current.findLastIndex((item) => item.role === 'user' && item.content === text && item.id.startsWith('local-'));
      return index < 0 ? current : current.filter((_, itemIndex) => itemIndex !== index);
    });
    void send(text);
  };

  const reportMessage = (message: TutorMessage) => {
    if (!token || message.role !== 'assistant') return;
    const submit = async (reason: ContentReportReason) => {
      try {
        await api.reportTutorMessage(token, message.id, reason);
        Alert.alert('感谢反馈', '这条 AI 回答已提交审核。');
      } catch (reasonValue) {
        Alert.alert('提交失败', reasonValue instanceof Error ? reasonValue.message : '请稍后重试');
      }
    };
    if (Platform.OS === 'android') {
      Alert.alert('举报这条 AI 回答', '请选择最符合的问题。', [
        { text: '内容不准确', onPress: () => void submit('inaccurate') },
        { text: '有害或不当', onPress: () => void submit('harmful') },
        { text: '更多', onPress: () => Alert.alert('其他问题类型', undefined, [
          { text: '涉及隐私', onPress: () => void submit('privacy') },
          { text: '其他问题', onPress: () => void submit('other') },
          { text: '取消', style: 'cancel' },
        ]) },
      ]);
      return;
    }
    Alert.alert('举报这条 AI 回答', '请选择最符合的问题。', [
      { text: '内容不准确', onPress: () => void submit('inaccurate') },
      { text: '有害或不当', onPress: () => void submit('harmful') },
      { text: '涉及隐私', onPress: () => void submit('privacy') },
      { text: '其他问题', onPress: () => void submit('other') },
      { text: '取消', style: 'cancel' },
    ]);
  };

  return <Screen scroll={false}><KeyboardAvoidingView style={styles.page} behavior={Platform.OS === 'ios' ? 'padding' : undefined} keyboardVerticalOffset={88}><View style={styles.identity}><View style={styles.identityMain}><View style={styles.avatar}><Ionicons name="sparkles" size={18} color={colors.accent} /></View><View><Text style={styles.name}>你的专属学习导师</Text><Text style={styles.status}><Text style={[styles.dot, availability?.available === false && styles.dotPaused]}>● </Text>{availability?.available === false ? '当前不可用' : '已了解你的学习目标'}</Text></View></View><Pressable accessibilityLabel="查看学习记忆" onPress={() => router.push('/memory')} style={styles.memoryLink}><Ionicons name="library-outline" size={17} color={colors.primary} /><Text style={styles.memoryLinkText}>记忆</Text></Pressable></View>{loading ? <View style={styles.center}><ActivityIndicator color={colors.primary} /><Text style={styles.loadingText}>正在检查 Tutor 状态…</Text></View> : error && !availability ? <View style={styles.center}><Text style={styles.errorTitle}>暂时没有连接上 Tutor</Text><Text style={styles.errorText}>{error}</Text><Button title="重新加载" variant="secondary" onPress={load} /></View> : availability && !availability.available ? <View style={styles.center}><View style={styles.unavailableIcon}><Ionicons name="shield-checkmark-outline" size={28} color={colors.primary} /></View><Text style={styles.errorTitle}>AI Tutor 暂不可用</Text><Text style={styles.errorText}>{availability.reason || '请稍后再试，其他学习功能仍可正常使用。'}</Text>{availability.canRequestConsent ? <Button title="前往协议与隐私" onPress={() => router.push('/legal-consent')} /> : <Button title="返回首页" variant="secondary" onPress={() => router.replace('/home')} />}</View> : <FlatList ref={listRef} data={messages} keyExtractor={(item) => item.id} contentContainerStyle={styles.list} ListEmptyComponent={<View style={styles.empty}><Text style={styles.emptyTitle}>你好，{profile?.nickname}。</Text><Text style={styles.emptyText}>我是你的专属 AI Tutor。我们可以从今天的学习安排开始，也可以聊聊最近遇到的难题。</Text><Pressable onPress={() => void send(starter)} style={styles.suggestion}><Text style={styles.suggestionText}>{starter}</Text><Ionicons name="arrow-forward" size={16} color={colors.primary} /></Pressable></View>} renderItem={({ item }) => <MessageBubble item={item} onReport={() => reportMessage(item)} />} ListFooterComponent={sending ? <View style={[styles.bubble, styles.tutorBubble, styles.thinking]}><View style={styles.thinkingDot} /><View style={styles.thinkingDot} /><View style={styles.thinkingDot} /><Text style={styles.thinkingText}>Tutor 正在思考</Text></View> : failedMessage ? <Pressable style={styles.retry} onPress={retry}><Ionicons name="refresh" size={15} color={colors.danger} /><Text style={styles.retryText}>{error} 点击重试</Text></Pressable> : null} /> }{availability?.available ? <View style={styles.composer}><TextInput value={input} onChangeText={setInput} placeholder="问问你的 Tutor…" placeholderTextColor="#8B9690" multiline maxLength={1000} style={styles.input} /><Pressable disabled={!input.trim() || sending} onPress={() => void send()} style={[styles.send, (!input.trim() || sending) && styles.sendDisabled]}><Ionicons name="arrow-up" size={20} color={colors.white} /></Pressable></View> : null}</KeyboardAvoidingView></Screen>;
}

function MessageBubble({ item, onReport }: { item: TutorMessage; onReport(): void }) {
  const fromUser = item.role === 'user';
  return <View style={[styles.bubble, fromUser ? styles.userBubble : styles.tutorBubble]}>
    <Text style={[styles.message, fromUser && styles.userMessage]}>{item.content}</Text>
    {!fromUser ? <View style={styles.aiMeta}><Text style={styles.aiLabel}>AI 生成内容 · 请核验</Text><Pressable accessibilityLabel="举报这条 AI 回答" onPress={onReport}><Text style={styles.report}>举报</Text></Pressable></View> : null}
  </View>;
}

const styles = StyleSheet.create({ page: { flex: 1 }, identity: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingHorizontal: 20, paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: colors.border }, identityMain: { flexDirection: 'row', gap: 12, alignItems: 'center' }, avatar: { width: 42, height: 42, borderRadius: 15, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' }, name: { color: colors.text, fontWeight: '700' }, status: { color: colors.textMuted, fontSize: 11, marginTop: 3 }, dot: { color: '#5A9A76' }, dotPaused: { color: colors.danger }, memoryLink: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: colors.primarySoft, borderRadius: radius.pill, paddingHorizontal: 10, paddingVertical: 7 }, memoryLinkText: { color: colors.primary, fontSize: 11, fontWeight: '700' }, center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 36, gap: 14 }, unavailableIcon: { width: 58, height: 58, borderRadius: 20, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' }, loadingText: { color: colors.textMuted }, errorTitle: { color: colors.text, fontWeight: '800', fontSize: 20 }, errorText: { color: colors.textMuted, textAlign: 'center', lineHeight: 21, marginBottom: 8 }, list: { flexGrow: 1, padding: 18, gap: 12 }, empty: { backgroundColor: colors.primarySoft, borderRadius: radius.lg, padding: 22, marginBottom: 10 }, emptyTitle: { fontSize: 22, color: colors.primary, fontWeight: '800' }, emptyText: { color: colors.textMuted, lineHeight: 23, marginTop: 9 }, suggestion: { marginTop: 18, borderRadius: radius.md, backgroundColor: colors.surface, padding: 15, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }, suggestionText: { color: colors.primary, fontWeight: '600' }, bubble: { maxWidth: '86%', paddingHorizontal: 16, paddingVertical: 12, borderRadius: 20 }, userBubble: { backgroundColor: colors.primary, alignSelf: 'flex-end', borderBottomRightRadius: 6 }, tutorBubble: { backgroundColor: colors.surface, alignSelf: 'flex-start', borderWidth: 1, borderColor: colors.border, borderBottomLeftRadius: 6 }, message: { color: colors.text, lineHeight: 23, fontSize: 15 }, userMessage: { color: colors.white }, aiMeta: { flexDirection: 'row', justifyContent: 'space-between', gap: 16, marginTop: 9, paddingTop: 8, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border }, aiLabel: { color: colors.textMuted, fontSize: 10 }, report: { color: colors.danger, fontSize: 10, fontWeight: '700' }, thinking: { flexDirection: 'row', alignItems: 'center', gap: 5 }, thinkingDot: { width: 5, height: 5, borderRadius: 3, backgroundColor: colors.accent }, thinkingText: { color: colors.textMuted, fontSize: 12, marginLeft: 4 }, retry: { alignSelf: 'flex-end', flexDirection: 'row', gap: 5, alignItems: 'center', maxWidth: '90%' }, retryText: { color: colors.danger, fontSize: 12 }, composer: { flexDirection: 'row', alignItems: 'flex-end', gap: 10, borderTopWidth: 1, borderTopColor: colors.border, backgroundColor: colors.surface, padding: 12 }, input: { flex: 1, maxHeight: 110, minHeight: 46, backgroundColor: colors.background, borderRadius: 17, paddingHorizontal: 15, paddingTop: 12, color: colors.text, fontSize: 15 }, send: { width: 46, height: 46, borderRadius: 17, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' }, sendDisabled: { opacity: 0.35 } });
