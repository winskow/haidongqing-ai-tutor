import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, FlatList, KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import type { TutorMessage } from '@/types';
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
  const listRef = useRef<FlatList<TutorMessage>>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true); setError(undefined);
    try {
      const conversation = await api.getConversation(token);
      setConversationId(conversation.id); setMessages(conversation.messages);
    } catch (reason) { setError(reason instanceof Error ? reason.message : '加载对话失败'); }
    finally { setLoading(false); }
  }, [token]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => { if (messages.length) requestAnimationFrame(() => listRef.current?.scrollToEnd({ animated: true })); }, [messages, sending]);

  const send = async (value = input) => {
    const text = value.trim();
    if (!text || !token || sending) return;
    const optimistic: TutorMessage = { id: `local-${Date.now()}`, role: 'user', content: text, createdAt: new Date().toISOString() };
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

  return <Screen scroll={false}><KeyboardAvoidingView style={styles.page} behavior={Platform.OS === 'ios' ? 'padding' : undefined} keyboardVerticalOffset={88}><View style={styles.identity}><View style={styles.identityMain}><View style={styles.avatar}><Ionicons name="sparkles" size={18} color={colors.accent} /></View><View><Text style={styles.name}>你的专属学习导师</Text><Text style={styles.status}><Text style={styles.dot}>● </Text>已了解你的学习目标</Text></View></View><Pressable accessibilityLabel="查看学习记忆" onPress={() => router.push('/memory')} style={styles.memoryLink}><Ionicons name="library-outline" size={17} color={colors.primary} /><Text style={styles.memoryLinkText}>记忆</Text></Pressable></View>{loading ? <View style={styles.center}><ActivityIndicator color={colors.primary} /><Text style={styles.loadingText}>正在找回你们的对话…</Text></View> : error && messages.length === 0 ? <View style={styles.center}><Text style={styles.errorTitle}>暂时没有连接上 Tutor</Text><Text style={styles.errorText}>{error}</Text><Button title="重新加载" variant="secondary" onPress={load} /></View> : <FlatList ref={listRef} data={messages} keyExtractor={(item) => item.id} contentContainerStyle={styles.list} ListEmptyComponent={<View style={styles.empty}><Text style={styles.emptyTitle}>你好，{profile?.nickname}。</Text><Text style={styles.emptyText}>我是你的专属 AI Tutor。我们可以从今天的学习安排开始，也可以聊聊最近遇到的难题。</Text><Pressable onPress={() => void send(starter)} style={styles.suggestion}><Text style={styles.suggestionText}>{starter}</Text><Ionicons name="arrow-forward" size={16} color={colors.primary} /></Pressable></View>} renderItem={({ item }) => <View style={[styles.bubble, item.role === 'user' ? styles.userBubble : styles.tutorBubble]}><Text style={[styles.message, item.role === 'user' && styles.userMessage]}>{item.content}</Text></View>} ListFooterComponent={sending ? <View style={[styles.bubble, styles.tutorBubble, styles.thinking]}><View style={styles.thinkingDot} /><View style={styles.thinkingDot} /><View style={styles.thinkingDot} /><Text style={styles.thinkingText}>Tutor 正在思考</Text></View> : failedMessage ? <Pressable style={styles.retry} onPress={retry}><Ionicons name="refresh" size={15} color={colors.danger} /><Text style={styles.retryText}>{error} 点击重试</Text></Pressable> : null} /> }<View style={styles.composer}><TextInput value={input} onChangeText={setInput} placeholder="问问你的 Tutor…" placeholderTextColor="#8B9690" multiline maxLength={1000} style={styles.input} /><Pressable disabled={!input.trim() || sending} onPress={() => void send()} style={[styles.send, (!input.trim() || sending) && styles.sendDisabled]}><Ionicons name="arrow-up" size={20} color={colors.white} /></Pressable></View></KeyboardAvoidingView></Screen>;
}
const styles = StyleSheet.create({ page: { flex: 1 }, identity: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingHorizontal: 20, paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: colors.border }, identityMain: { flexDirection: 'row', gap: 12, alignItems: 'center' }, avatar: { width: 42, height: 42, borderRadius: 15, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' }, name: { color: colors.text, fontWeight: '700' }, status: { color: colors.textMuted, fontSize: 11, marginTop: 3 }, dot: { color: '#5A9A76' }, memoryLink: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: colors.primarySoft, borderRadius: radius.pill, paddingHorizontal: 10, paddingVertical: 7 }, memoryLinkText: { color: colors.primary, fontSize: 11, fontWeight: '700' }, center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 36, gap: 14 }, loadingText: { color: colors.textMuted }, errorTitle: { color: colors.text, fontWeight: '800', fontSize: 20 }, errorText: { color: colors.textMuted, textAlign: 'center', lineHeight: 21, marginBottom: 8 }, list: { flexGrow: 1, padding: 18, gap: 12 }, empty: { backgroundColor: colors.primarySoft, borderRadius: radius.lg, padding: 22, marginBottom: 10 }, emptyTitle: { fontSize: 22, color: colors.primary, fontWeight: '800' }, emptyText: { color: colors.textMuted, lineHeight: 23, marginTop: 9 }, suggestion: { marginTop: 18, borderRadius: radius.md, backgroundColor: colors.surface, padding: 15, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }, suggestionText: { color: colors.primary, fontWeight: '600' }, bubble: { maxWidth: '86%', paddingHorizontal: 16, paddingVertical: 12, borderRadius: 20 }, userBubble: { backgroundColor: colors.primary, alignSelf: 'flex-end', borderBottomRightRadius: 6 }, tutorBubble: { backgroundColor: colors.surface, alignSelf: 'flex-start', borderWidth: 1, borderColor: colors.border, borderBottomLeftRadius: 6 }, message: { color: colors.text, lineHeight: 23, fontSize: 15 }, userMessage: { color: colors.white }, thinking: { flexDirection: 'row', alignItems: 'center', gap: 5 }, thinkingDot: { width: 5, height: 5, borderRadius: 3, backgroundColor: colors.accent }, thinkingText: { color: colors.textMuted, fontSize: 12, marginLeft: 4 }, retry: { alignSelf: 'flex-end', flexDirection: 'row', gap: 5, alignItems: 'center', maxWidth: '90%' }, retryText: { color: colors.danger, fontSize: 12 }, composer: { flexDirection: 'row', alignItems: 'flex-end', gap: 10, borderTopWidth: 1, borderTopColor: colors.border, backgroundColor: colors.surface, padding: 12 }, input: { flex: 1, maxHeight: 110, minHeight: 46, backgroundColor: colors.background, borderRadius: 17, paddingHorizontal: 15, paddingTop: 12, color: colors.text, fontSize: 15 }, send: { width: 46, height: 46, borderRadius: 17, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' }, sendDisabled: { opacity: 0.35 } });
