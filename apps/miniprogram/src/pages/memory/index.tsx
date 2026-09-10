import { Button, Switch, Text, View } from '@tarojs/components';
import Taro, { useDidShow } from '@tarojs/taro';
import { useCallback, useState } from 'react';
import type { MemoryOverview, MemoryType, StudentMemory } from '@haidongqing/contracts';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

const typeLabels: Record<MemoryType, string> = {
  learning_preference: '讲解偏好',
  learning_difficulty: '学习难点',
  study_habit: '学习习惯',
  motivation: '目标动力',
  commitment: '学习约定',
  other: '其他记忆',
};

export default function MemoryPage() {
  const [overview, setOverview] = useState<MemoryOverview | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const token = session.getToken();
    if (!token) { setError('请先登录后管理学习记忆'); return; }
    setLoading(true); setError('');
    try { setOverview(await api.getMemory(token)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : '学习记忆加载失败'); }
    finally { setLoading(false); }
  }, []);

  useDidShow(() => { void load(); });

  const toggle = async (enabled: boolean) => {
    const token = session.getToken();
    if (!token || saving) return;
    setSaving(true); setError('');
    try { setOverview(await api.setMemoryEnabled(token, enabled)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : '记忆设置失败'); }
    finally { setSaving(false); }
  };

  const remove = async (memory: StudentMemory) => {
    const token = session.getToken();
    if (!token || deletingId) return;
    const result = await Taro.showModal({
      title: '删除这条记忆？', content: memory.content, confirmText: '删除', confirmColor: '#B42318',
    });
    if (!result.confirm) return;
    setDeletingId(memory.id); setError('');
    try {
      await api.deleteMemory(token, memory.id);
      setOverview((current) => current ? { ...current, memories: current.memories.filter((item) => item.id !== memory.id) } : current);
      await Taro.showToast({ title: '记忆已删除', icon: 'success' });
    } catch (reason) { setError(reason instanceof Error ? reason.message : '记忆删除失败'); }
    finally { setDeletingId(''); }
  };

  const clearAll = async () => {
    const token = session.getToken();
    if (!token || saving) return;
    const result = await Taro.showModal({
      title: '清除全部学习记忆？',
      content: '长期记忆和滚动摘要将被删除，原始聊天记录仍会保留。此操作无法撤销。',
      confirmText: '全部清除', confirmColor: '#B42318',
    });
    if (!result.confirm) return;
    setSaving(true); setError('');
    try {
      await api.clearMemory(token);
      setOverview((current) => current ? { ...current, memories: [], conversationSummary: undefined } : current);
      await Taro.showToast({ title: '学习记忆已清除', icon: 'success' });
    } catch (reason) { setError(reason instanceof Error ? reason.message : '学习记忆清除失败'); }
    finally { setSaving(false); }
  };

  if (!session.getToken()) return <View className='emptyPage'>请先在“学习”页完成微信登录。</View>;

  return <View className='page'>
    <View className='hero'>
      <Text className='eyebrow'>AI 学习记忆</Text>
      <Text className='title'>Tutor 记住了什么</Text>
      <Text className='heroCopy'>Tutor 只读取滚动摘要和少量相关记忆，不会在每次回答时重复发送全部聊天历史。</Text>
    </View>

    <View className='setting card'>
      <View className='settingCopy'>
        <Text className='cardTitle'>长期学习记忆</Text>
        <Text className='muted'>{overview?.enabled ? '正在用于个性化辅导' : '已停止提取和读取长期记忆'}</Text>
      </View>
      <Switch checked={Boolean(overview?.enabled)} disabled={!overview || saving} color='#176B4D' onChange={(event) => void toggle(event.detail.value)} />
    </View>

    {loading && !overview ? <View className='card muted'>正在读取学习记忆…</View> : null}
    {error ? <View className='errorCard'><Text>{error}</Text><Text className='retry' onClick={() => void load()}>重新加载</Text></View> : null}

    {overview?.conversationSummary ? <View className='summary card'>
      <Text className='sectionKicker'>对话滚动摘要</Text>
      <Text className='summaryText'>{overview.conversationSummary}</Text>
    </View> : null}

    <View className='sectionHead'>
      <Text className='sectionTitle'>长期记忆 · {overview?.memories.length || 0}</Text>
      {overview?.memories.length ? <Text className='clear' onClick={() => void clearAll()}>全部清除</Text> : null}
    </View>
    {overview && overview.memories.length === 0 ? <View className='emptyCard'>
      <Text className='emptyTitle'>还没有长期记忆</Text>
      <Text className='muted'>你可以在 Tutor 中说“请记住，我更喜欢先看例题再练习”。稳定的学习偏好、难点和习惯会沉淀在这里。</Text>
    </View> : null}
    {(overview?.memories || []).map((memory) => <View className='memory card' key={memory.id}>
      <View className='memoryHead'>
        <View className='tags'><Text className='typeTag'>{typeLabels[memory.memoryType]}</Text>{memory.subject ? <Text className='subjectTag'>{memory.subject}</Text> : null}</View>
        <Button className='deleteButton' loading={deletingId === memory.id} onClick={() => void remove(memory)}>删除</Button>
      </View>
      <Text className='memoryText'>{memory.content}</Text>
      <Text className='confidence'>可信度 {Math.round(memory.confidence * 100)}% · 重要度 {memory.importance}/5</Text>
    </View>)}
    <Text className='privacy'>你可以随时删除或关闭记忆。系统只应记录学习辅导所需的客观信息，不使用人格或心理标签。</Text>
  </View>;
}
